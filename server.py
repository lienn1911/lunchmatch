import json
import math
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit
from wsgiref.simple_server import make_server

ROOT = Path(__file__).resolve().parent
DB = os.environ.get("LUNCHMATCH_DB", str(ROOT / "lunchmatch.sqlite3"))
ZONES = {"subang": "Subang Jaya campus", "lakeside": "Taylor’s Lakeside"}
WINDOWS = {"early": "11:30–12:30", "noon": "12:00–13:00", "late": "12:30–13:30"}
TAGS = {"dairy", "egg", "fish", "gluten", "nuts", "shellfish", "soy"}
STATIC = {
    "/brand.png": ("brand.png", "image/png"),
    "/restaurant.png": ("restaurant.png", "image/png"),
    "/mystery.png": ("mystery.png", "image/png"),
    "/empty.png": ("empty.png", "image/png"),
    "/app-192.png": ("app-192.png", "image/png"),
    "/app-512.png": ("app-512.png", "image/png"),
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
SKU = re.compile(r"[A-Za-z0-9_-]{12}")
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


class Problem(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status


def connect():
    db = sqlite3.connect(DB, timeout=8)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with closing(connect()) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS groups (
              id TEXT PRIMARY KEY, host TEXT NOT NULL, zone TEXT NOT NULL,
              slot TEXT NOT NULL, pickup TEXT NOT NULL, closes INTEGER NOT NULL,
              capacity INTEGER NOT NULL, options TEXT NOT NULL,
              choice INTEGER, link TEXT, done INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS members (
              group_id TEXT NOT NULL, person TEXT NOT NULL, budget INTEGER NOT NULL,
              avoid TEXT NOT NULL, PRIMARY KEY (group_id, person)
            );
            CREATE TABLE IF NOT EXISTS feedback (
              group_id TEXT NOT NULL, person TEXT NOT NULL, minutes INTEGER NOT NULL,
              saved INTEGER NOT NULL, again INTEGER NOT NULL, PRIMARY KEY(group_id, person)
            );
            CREATE TABLE IF NOT EXISTS meal_picks (
              group_id TEXT NOT NULL, person TEXT NOT NULL, dish TEXT NOT NULL, PRIMARY KEY(group_id, person)
            );
        """)
        cols = {row["name"] for row in db.execute("PRAGMA table_info(groups)")}
        if "pickup_lat" not in cols:
            db.execute("ALTER TABLE groups ADD COLUMN pickup_lat REAL")
        if "pickup_lon" not in cols:
            db.execute("ALTER TABLE groups ADD COLUMN pickup_lon REAL")
        for col, definition in (("mode", "TEXT NOT NULL DEFAULT 'legacy'"), ("restaurant", "TEXT"), ("restaurant_link", "TEXT"), ("outcome", "TEXT"), ("neighbourhood", "TEXT")):
            if col not in cols:
                db.execute(f"ALTER TABLE groups ADD COLUMN {col} {definition}")


def public_point(payload):
    # Only the explicitly supplied public meetup point is accepted.
    point = payload.get("point")
    if point is None:
        return None, None
    if not isinstance(point, dict):
        raise Problem("Enter a public pickup pin.")
    lat, lon = point.get("lat"), point.get("lon")
    for value, limit in ((lat, 90), (lon, 180)):
        if type(value) not in (int, float) or not -limit <= value <= limit or not math.isfinite(value):
            raise Problem("Enter a valid public pickup latitude and longitude.")
    return round(lat, 2), round(lon, 2)


def bounded(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise Problem(f"{label} must be between {low} and {high}.")
    return value


def words(value, length, label):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= length:
        raise Problem(f"Enter {label} (up to {length} characters).")
    return value.strip()


def tags(value):
    if not isinstance(value, list) or any(not isinstance(x, str) or x not in TAGS for x in value):
        raise Problem("Choose valid ingredient labels.")
    return sorted(set(value))


def preferences(payload):
    return bounded(payload.get("budget"), 5, 200, "Budget"), tags(payload.get("avoid", []))


def grab_link(value):
    value = words(value, 1000, "a Grab group-order link")
    if re.search(r"[\x00-\x20\x7f\\]", value):
        raise Problem("Paste the HTTPS link copied from Grab.")
    try:
        url = urlsplit(value)
        valid = (url.scheme == "https" and url.netloc.lower() in
                 {"r.grab.com", "food.grab.com", "grb.to", "grab.onelink.me"}
                 and url.path not in ("", "/"))
    except ValueError:
        valid = False
    if not valid:
        raise Problem("Paste the HTTPS link copied from Grab.")
    return value


def verified_dishes(entries):
    if not isinstance(entries, list) or not 1 <= len(entries) <= 12 or any(not isinstance(o, dict) for o in entries):
        raise Problem("Add one to twelve dishes.")
    dishes = []
    for o in entries:
        dishes.append({"name": words(o.get("name"), 80, "a dish name"),
                       "price": bounded(o.get("price"), 5, 200, "Dish price"),
                       "checked": o.get("checked") is True,
                       "contains": tags(o.get("contains", []))})
    if not any(o["checked"] for o in dishes):
        raise Problem("Confirm the ingredient information for at least one dish.")
    return dishes


def suitable(dishes, budget, avoid):
    return [o for o in dishes if o["checked"] and o["price"] <= budget and
            not set(avoid).intersection(o["contains"])]


def resolve_official(db, now):
    # Resolve at the deadline, once. The stored verdict is reused on later reads.
    due = db.execute("SELECT id, options FROM groups WHERE mode='official' AND done=0 AND closes<=? AND outcome IS NULL", (now,)).fetchall()
    for row in due:
        diners = db.execute("SELECT * FROM members WHERE group_id=?", (row["id"],)).fetchall()
        dishes = json.loads(row["options"])
        matches = [(d["person"], suitable(dishes, d["budget"], json.loads(d["avoid"]))) for d in diners]
        assignments = [(person, secrets.choice(eligible)) for person, eligible in matches if eligible]
        state = "ready" if len(assignments) >= 2 else "not_formed"
        if state == "ready":
            db.executemany("INSERT INTO meal_picks VALUES(?,?,?)",
                           [(row["id"], person, json.dumps(dish)) for person, dish in assignments])
        db.execute("UPDATE groups SET outcome=? WHERE id=?", (state, row["id"]))


def official_routes(db, path, method, person, payload, now):
    if path == "/api/official" and method == "POST":
        configured = os.environ.get("LUNCHMATCH_ORGANIZER_KEY", "")
        supplied = payload.get("key", "")
        if not configured or not isinstance(supplied, str) or not secrets.compare_digest(configured.encode(), supplied.encode()):
            raise Problem("Organizer access required.", 403)
        dishes = verified_dishes(payload.get("dishes"))
        restaurant = words(payload.get("restaurant"), 80, "a restaurant name")
        pickup = words(payload.get("pickup"), 100, "a public pickup point")
        neighbourhood = words(payload.get("neighbourhood"), 80, "a neighbourhood")
        url = grab_link(payload.get("restaurantLink"))
        minutes = bounded(payload.get("minutes"), 1 if os.getenv("LUNCHMATCH_DEMO") == "1" else 5, 120, "Joining time")
        cap = bounded(payload.get("capacity"), 2, 10, "Group size")
        slot = payload.get("slot")
        if not isinstance(slot, str) or slot not in WINDOWS:
            raise Problem("Choose a lunch window.")
        lat, lon = public_point(payload)
        gid = secrets.token_urlsafe(9)
        db.execute("""INSERT INTO groups(id,host,zone,slot,pickup,closes,capacity,options,pickup_lat,pickup_lon,mode,restaurant,restaurant_link,neighbourhood)
                      VALUES(?,?,'public',?,?,?,?,?,?,?,'official',?,?,?)""",
                   (gid, person, slot, pickup, now+minutes*60, cap, json.dumps(dishes), lat, lon, restaurant, url, neighbourhood))
        return {"id": gid}
    if path == "/api/solo" and method == "POST":
        budget, avoid = preferences(payload)
        gid = payload.get("group")
        if not isinstance(gid, str):
            raise Problem("Select a mystery lunch menu.")
        row = db.execute("SELECT * FROM groups WHERE id=? AND mode='official' AND (done=0 OR link IS NOT NULL) AND closes>=?", (gid, now-86400)).fetchone()
        if row is None:
            raise Problem("That menu isn’t available for solo lunch now.", 409)
        eligible = suitable(json.loads(row["options"]), budget, avoid)
        if not eligible:
            raise Problem("No verified dish on this menu matches your budget and preferences.", 409)
        return {"dish": secrets.choice(eligible), "restaurant": row["restaurant"], "restaurantLink": None if os.getenv("LUNCHMATCH_DEMO") == "1" else row["restaurant_link"]}
    return None


def group_view(row, people, person, now, feedback=False, meal=None):
    mine = next((m for m in people if m["person"] == person), None)
    joined = mine is not None
    clock = datetime.fromtimestamp(row["closes"], timezone(timedelta(hours=8)))
    end_hour, end_min = map(int, re.findall(r"\d{2}", WINDOWS[row["slot"]])[-2:])
    date = clock.date() + timedelta(days=int((clock.hour, clock.minute) >= (end_hour, end_min)))
    options = json.loads(row["options"])
    limits = [m["budget"] for m in people]
    restrictions = set().union(*(json.loads(m["avoid"]) for m in people))
    feasible = [i for i, o in enumerate(options) if limits and o["price"] <= min(limits)
                and (not restrictions or o["checked"])
                and not restrictions.intersection(o["contains"])]
    choice = row["choice"]
    state = ("finished" if row["done"] else "handoff" if row["link"] else
             "matched" if choice is not None else "closed" if now >= row["closes"] else "open")
    mode = row["mode"]
    host = row["host"] == person
    if mode == "official" and not row["done"] and not row["link"] and row["outcome"]:
        state = "matched" if row["outcome"] == "ready" else "not_formed"
    return {
        "mode": mode, "lunchDate": date.isoformat(), "myPreferences": {"budget": mine["budget"], "avoid": json.loads(mine["avoid"])} if mine else None, "restaurant": {"name": row["restaurant"], "price": options[0]["price"]} if mode == "regular" or mode == "official" and state != "open" and (joined or host) else None,
        "meal": meal, "neighbourhood": row["neighbourhood"], "soloAvailable": mode == "official" and (not row["done"] or bool(row["link"])) and now <= row["closes"]+86400,
        "id": row["id"], "zone": row["zone"], "slot": row["slot"], "pickup": row["pickup"],
        "areaPoint": {"lat": row["pickup_lat"], "lon": row["pickup_lon"]} if row["pickup_lat"] is not None and row["pickup_lon"] is not None else None,
        "closes": row["closes"], "capacity": row["capacity"], "count": len(people),
        "optionCount": len(options), "state": state, "joined": joined, "host": row["host"] == person,
        "choice": options[choice] if joined and choice is not None else None,
        "fits": len(feasible) if joined else None,
        "link": row["link"] if os.getenv("LUNCHMATCH_DEMO") != "1" and state == "handoff" and (host or joined and (mode != "official" or meal is not None)) else None,
        "feedbackSent": feedback, "completedLunch": bool(row["done"] and row["link"]),
    }, feasible


def api(db, path, method, person, payload, now):
    if path == "/api/config" and method == "GET":
        return {"zones": ZONES, "windows": WINDOWS, "tags": sorted(TAGS), "demo": os.getenv("LUNCHMATCH_DEMO") == "1"}
    handled = official_routes(db, path, method, person, payload, now)
    if handled is not None:
        return handled
    if path == "/api/groups" and method == "POST":
        if payload.get("slot") not in WINDOWS:
            raise Problem("Choose a lunch window.")
        zone = payload.get("zone")
        zone = zone if isinstance(zone, str) and zone in ZONES else "public"
        lat, lon = public_point(payload)
        mins = bounded(payload.get("minutes"), 5, 120, "Joining time")
        cap = bounded(payload.get("capacity"), 2, 10, "Group size")
        budget, avoid = preferences(payload)
        pickup = words(payload.get("pickup"), 100, "a public pickup point")
        entries = payload.get("options")
        if not isinstance(entries, list) or not 1 <= len(entries) <= 5 or any(not isinstance(o, dict) for o in entries):
            raise Problem("Add one to five restaurants.")
        options = [{"name": words(o.get("name"), 80, "a restaurant name"),
                    "price": bounded(o.get("price"), 5, 200, "Estimated meal price"),
                    "checked": o.get("checked") is True,
                    "contains": tags(o.get("contains", []))} for o in entries]
        mode = "regular" if payload.get("mode") == "regular" else "legacy"
        if mode == "regular" and len(options) != 1:
            raise Problem("Choose one restaurant for a regular group.")
        neighbourhood = words(payload.get("neighbourhood"), 80, "a neighbourhood") if payload.get("neighbourhood") else None
        gid = secrets.token_urlsafe(9)
        db.execute("INSERT INTO groups(id,host,zone,slot,pickup,closes,capacity,options,pickup_lat,pickup_lon,mode,restaurant,neighbourhood) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (gid, person, zone, payload["slot"], pickup, now + mins * 60, cap, json.dumps(options), lat, lon, mode, options[0]["name"] if mode == "regular" else None, neighbourhood))
        db.execute("INSERT INTO members VALUES(?,?,?,?)", (gid, person, budget, json.dumps(avoid)))
        return {"id": gid}
    if path == "/api/groups" and method == "GET":
        rows = db.execute("""SELECT g.* FROM groups g WHERE (g.done=0 AND g.choice IS NULL AND g.closes>?)
                            OR (g.mode='official' AND (g.done=0 OR g.link IS NOT NULL) AND g.closes>=?)
                            OR EXISTS(SELECT 1 FROM members m WHERE m.group_id=g.id AND m.person=?)
                            OR g.host=?
                            ORDER BY g.closes DESC""", (now, now-86400, person, person)).fetchall()
        groups = []
        for row in rows:
            people = db.execute("SELECT * FROM members WHERE group_id=?", (row["id"],)).fetchall()
            feedback = db.execute("SELECT 1 FROM feedback WHERE group_id=? AND person=?", (row["id"], person)).fetchone()
            groups.append(group_view(row, people, person, now, bool(feedback))[0])
        return {"groups": groups}
    parts = path.split("/")
    if len(parts) not in (4, 5) or parts[1:3] != ["api", "groups"] or not SKU.fullmatch(parts[3]):
        raise Problem("Page not found.", 404)
    gid = parts[3]
    row = db.execute("SELECT * FROM groups WHERE id=?", (gid,)).fetchone()
    if row is None:
        raise Problem("This lunch group could not be found.", 404)
    people = db.execute("SELECT * FROM members WHERE group_id=?", (gid,)).fetchall()
    sent = db.execute("SELECT 1 FROM feedback WHERE group_id=? AND person=?", (gid, person)).fetchone() is not None
    pick = db.execute("SELECT dish FROM meal_picks WHERE group_id=? AND person=?", (gid, person)).fetchone()
    view, feasible = group_view(row, people, person, now, sent, json.loads(pick["dish"]) if pick else None)
    if len(parts) == 4 and method == "GET":
        return view
    if len(parts) != 5 or method != "POST":
        raise Problem("Page not found.", 404)
    action = parts[4]
    if action == "join":
        budget, avoid = preferences(payload)
        if view["state"] != "open":
            raise Problem("This group is no longer accepting members.", 409)
        if row["mode"] == "official" and view["host"]:
            raise Problem("Organizers run the group; use the solo option to try a dish.", 409)
        if row["mode"] == "regular" and budget < view["restaurant"]["price"]:
            raise Problem("This restaurant’s meal estimate is above your budget.", 409)
        if row["mode"] == "official" and not suitable(json.loads(row["options"]), budget, avoid):
            raise Problem("No verified dish fits your budget and preferences.", 409)
        if not view["joined"]:
            if view["count"] >= view["capacity"]:
                raise Problem("This lunch group is full.", 409)
            db.execute("INSERT INTO members VALUES(?,?,?,?)", (gid, person, budget, json.dumps(avoid)))
        elif row["mode"] == "official":
            db.execute("UPDATE members SET budget=?, avoid=? WHERE group_id=? AND person=?", (budget, json.dumps(avoid), gid, person))
    elif action == "leave":
        if not view["joined"] or view["host"] or not (view["state"] == "open" or row["mode"] == "legacy" and view["state"] == "matched" and now < row["closes"]):
            raise Problem("You can only leave an open group. Hosts can close theirs.", 409)
        db.execute("DELETE FROM members WHERE group_id=? AND person=?", (gid, person))
    elif action == "feedback":
        if not view["joined"] or view["state"] != "finished" or row["link"] is None:
            raise Problem("Feedback opens after the host ends the lunch.", 409)
        if type(payload.get("again")) is not bool:
            raise Problem("Choose whether you'd use LunchMatch again.")
        db.execute("INSERT OR REPLACE INTO feedback VALUES(?,?,?,?,?)",
                   (gid, person, bounded(payload.get("minutes"), 0, 240, "Wait time"),
                    bounded(payload.get("saved"), -100, 200, "Savings"), int(payload["again"])))
    else:
        if not view["host"]:
            raise Problem("Only the host can do that.", 403)
        if action == "reveal":
            if row["mode"] != "legacy":
                raise Problem("This group does not use a manual restaurant reveal.", 409)
            if view["state"] not in ("open", "closed") or len(people) < 2:
                raise Problem("At least two members are needed before the reveal.", 409)
            if not feasible:
                raise Problem("No option fits every budget and ingredient preference. Close this group and start one with different options.", 409)
            db.execute("UPDATE groups SET choice=? WHERE id=?", (secrets.choice(feasible), gid))
        elif action == "link":
            if view["state"] not in ("matched", "handoff") and not (row["mode"]=="regular" and view["state"] in ("open", "closed") and len(people)>=2):
                raise Problem("Wait for at least two people and a ready group before sharing a Grab link.", 409)
            db.execute("UPDATE groups SET link=? WHERE id=?", (grab_link(payload.get("link")), gid))
        elif action == "finish":
            if view["state"] != "handoff":
                raise Problem("Share the Grab link before ending the lunch.", 409)
            db.execute("UPDATE groups SET done=1 WHERE id=?", (gid,))
        elif action == "cancel":
            if view["state"] not in ("open", "closed", "matched", "not_formed"):
                raise Problem("This group cannot be cancelled now.", 409)
            db.execute("UPDATE groups SET done=1 WHERE id=?", (gid,))
        else:
            raise Problem("Page not found.", 404)
    return {"ok": True}


def application(env, start):
    path, method = env.get("PATH_INFO", "/"), env.get("REQUEST_METHOD", "GET")
    headers = [("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
               ("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")]
    if method == "GET" and path in STATIC:
        name, mime = STATIC[path]
        body = (ROOT / "web" / name).read_bytes()
        start("200 OK", headers + [("Content-Type", mime), ("Cache-Control", "no-cache")])
        return [body]
    cookie = SimpleCookie()
    try:
        cookie.load(env.get("HTTP_COOKIE", ""))
    except ValueError:
        cookie.clear()
    person = cookie["lm_session"].value if "lm_session" in cookie else ""
    if not TOKEN.fullmatch(person):
        person = secrets.token_urlsafe(32)
        secure = "; Secure" if env.get("wsgi.url_scheme") == "https" or os.getenv("LUNCHMATCH_SECURE_COOKIE") == "1" else ""
        headers.append(("Set-Cookie", f"lm_session={person}; HttpOnly; SameSite=Lax; Path=/; Max-Age=604800{secure}"))
    code = 200
    try:
        payload = {}
        if method == "POST":
            if env.get("CONTENT_TYPE", "").split(";")[0] != "application/json":
                raise Problem("Send JSON.")
            length = int(env.get("CONTENT_LENGTH") or 0)
            if not 1 <= length <= 16000:
                raise Problem("This request was too large or empty.")
            payload = json.loads(env["wsgi.input"].read(length))
            if not isinstance(payload, dict):
                raise Problem("Send a JSON object.")
        with closing(connect()) as db, db:
            now = int(time.time())
            db.execute("BEGIN IMMEDIATE" if method == "POST" or path.startswith("/api/groups") else "BEGIN")
            if path.startswith("/api/groups"):
                resolve_official(db, now)
            result = api(db, path, method, person, payload, now)
    except Problem as exc:
        code, result = exc.status, {"error": exc.message}
    except (ValueError, UnicodeError, TypeError):
        code, result = 400, {"error": "Check the values you entered."}
    messages = {200: "OK", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 409: "Conflict"}
    body = json.dumps(result).encode()
    start(f"{code} {messages[code]}", headers + [("Content-Type", "application/json"),
          ("Cache-Control", "no-store"), ("Content-Length", str(len(body)))])
    return [body]


if __name__ == "__main__":
    init_db()
    with make_server(os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8765")), application) as server:
        print(f"LunchMatch running at http://{server.server_name}:{server.server_port}", flush=True)
        server.serve_forever()
