import hashlib
import json
import math
import os
import re
import secrets
import sqlite3
import time
import pilot_box
from contextlib import closing
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from urllib.request import Request, urlopen
from wsgiref.simple_server import make_server

ROOT = Path(__file__).resolve().parent
DB = os.environ.get("LUNCHMATCH_DB", str(ROOT / "lunchmatch.sqlite3"))
ZONES = {"subang": "Subang Jaya campus", "lakeside": "Taylor’s Lakeside"}
WINDOWS = {"early": "11:30–12:30", "noon": "12:00–13:00", "late": "12:30–13:30"}
TAGS = {"dairy", "egg", "fish", "gluten", "nuts", "shellfish", "soy"}
STATIC = {
    "/shared-meals.png": ("shared-meals.png", "image/png"),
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
            CREATE TABLE IF NOT EXISTS group_names (
              group_id TEXT NOT NULL, person TEXT NOT NULL, nickname TEXT NOT NULL,
              PRIMARY KEY(group_id, person)
            );
            CREATE TABLE IF NOT EXISTS group_messages (
              id INTEGER PRIMARY KEY, group_id TEXT NOT NULL, member TEXT NOT NULL,
              sender TEXT NOT NULL, message TEXT NOT NULL, sent_at INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS group_message_thread ON group_messages(group_id, member, id);
            CREATE INDEX IF NOT EXISTS group_message_rate ON group_messages(sender, sent_at);
            CREATE TABLE IF NOT EXISTS feedback (
              group_id TEXT NOT NULL, person TEXT NOT NULL, minutes INTEGER NOT NULL,
              saved INTEGER NOT NULL, again INTEGER NOT NULL, PRIMARY KEY(group_id, person)
            );
            CREATE TABLE IF NOT EXISTS lunch_intents (
              person TEXT PRIMARY KEY, zone TEXT NOT NULL, slot TEXT NOT NULL,
              budget INTEGER NOT NULL, avoid TEXT NOT NULL, expires INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS lunch_intents_expiry ON lunch_intents(expires);
            CREATE TABLE IF NOT EXISTS meal_picks (
              group_id TEXT NOT NULL, person TEXT NOT NULL, dish TEXT NOT NULL, PRIMARY KEY(group_id, person)
            );
        """)
        pilot_box.init(db)
        cols = {row["name"] for row in db.execute("PRAGMA table_info(groups)")}
        if "pickup_lat" not in cols:
            db.execute("ALTER TABLE groups ADD COLUMN pickup_lat REAL")
        if "pickup_lon" not in cols:
            db.execute("ALTER TABLE groups ADD COLUMN pickup_lon REAL")
        for col, definition in (("mode", "TEXT NOT NULL DEFAULT 'legacy'"), ("restaurant", "TEXT"), ("restaurant_link", "TEXT"), ("outcome", "TEXT"), ("neighbourhood", "TEXT"), ("meet_at", "INTEGER"), ("nav_lat", "REAL"), ("nav_lon", "REAL"), ("arrived_at", "INTEGER")):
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


def preferences(payload, optional_budget=False):
    budget = payload.get("budget", 200) if optional_budget else payload.get("budget")
    return bounded(budget, 5, 200, "Budget"), tags(payload.get("avoid", []))


# The public Photon instance is for the small pilot; the provider URL can be
# replaced with a dedicated instance without changing the address picker.
PLACE_CACHE = OrderedDict()
PLACE_SELECTIONS = OrderedDict()
PLACE_NEXT_REQUEST = 0.0


def photon_places(query):
    endpoint = os.getenv("LUNCHMATCH_PHOTON_URL", "https://photon.komoot.io/api/")
    url = endpoint + "?" + urlencode({"q": query, "limit": 8, "countrycode": "MY"})
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "MealMatch address picker"})
    with urlopen(req, timeout=4) as res:
        data = json.loads(res.read(160000))
    results, seen = [], set()
    public = {"amenity", "shop", "tourism", "leisure", "public_transport", "railway", "aeroway", "office", "healthcare", "craft", "highway"}
    for feature in data.get("features", []):
        props = feature.get("properties", {})
        geometry = feature.get("geometry", {})
        if geometry.get("type") != "Point" or props.get("osm_key") not in public:
            continue
        if props.get("osm_key") == "highway" and props.get("osm_value") not in {"bus_stop", "rest_area", "services"}:
            continue
        if props.get("osm_value") in {"private", "residential", "apartments", "house"}:
            continue
        lon, lat = geometry.get("coordinates", [None, None])[:2]
        if type(lat) not in (int, float) or type(lon) not in (int, float) or not -90 <= lat <= 90 or not -180 <= lon <= 180:
            continue
        title = props.get("name") or props.get("street")
        if not title or not (props.get("city") or props.get("district") or props.get("postcode") or props.get("county")):
            continue
        parts = [title]
        street = " ".join(str(props[k]) for k in ("housenumber", "street") if props.get(k))
        for part in [street, props.get("district"), props.get("suburb"), props.get("city"),
                     props.get("postcode"), props.get("state"), props.get("country")]:
            if isinstance(part, str) and part.strip() and part.casefold() not in {v.casefold() for v in parts}:
                parts.append(part.strip())
        address = ", ".join(parts)
        marker = address.casefold()
        if marker in seen or len(address) > 180:
            continue
        seen.add(marker)
        results.append({"name": title, "address": address, "lat": round(lat, 5), "lon": round(lon, 5)})
        if len(results) == 5:
            break
    return results


def search_places(payload, person, now):
    global PLACE_NEXT_REQUEST
    query = words(payload.get("query"), 100, "a place name")
    if len(query) < 3:
        return {"places": []}
    key = query.casefold()
    cached = PLACE_CACHE.get(key)
    if cached and cached[0] > now:
        places = cached[1]
    else:
        tick = time.monotonic()
        if tick < PLACE_NEXT_REQUEST:
            raise Problem("Search is busy. Try again in a moment.", 429)
        PLACE_NEXT_REQUEST = tick + 1
        try:
            places = photon_places(query)
        except (OSError, ValueError, TypeError, AttributeError):
            raise Problem("Place search is temporarily unavailable. Try again.", 503) from None
        PLACE_CACHE[key] = (now + 600, places)
        PLACE_CACHE.move_to_end(key)
        if len(PLACE_CACHE) > 160:
            PLACE_CACHE.popitem(last=False)
    results = []
    for place in places:
        token = secrets.token_urlsafe(18)
        PLACE_SELECTIONS[token] = (now + 900, person, place)
        if len(PLACE_SELECTIONS) > 1500:
            PLACE_SELECTIONS.popitem(last=False)
        results.append({"token": token, "name": place["name"], "address": place["address"]})
    return {"places": results}


def selected_place(value, person, now):
    selected = PLACE_SELECTIONS.get(value) if isinstance(value, str) else None
    if selected is None or selected[0] <= now or selected[1] != person:
        raise Problem("Choose a pickup place from the search results.")
    return selected[2]


def map_pickup(raw):
    value = words(raw, 1800, "a map pin link")
    url = urlsplit(value)
    if url.scheme != "https" or url.netloc.lower() not in {"waze.com", "www.waze.com", "google.com", "www.google.com", "maps.google.com"}:
        raise Problem("Use a full Google Maps pin or Waze link.")
    params = parse_qs(url.query, max_num_fields=40)
    if url.netloc.lower() in {"waze.com", "www.waze.com"} and url.path.rstrip("/") in ("/ul", "/live-map/directions"):
        coords = params.get("ll", [""])[0]
        if not coords and params.get("to", [""])[0].startswith("ll."):
            coords = params["to"][0][3:]
    elif url.netloc.lower() not in {"waze.com", "www.waze.com"} and (url.path.startswith("/maps/") or url.path in ("/maps", "/")):
        coords = params.get("query", params.get("q", [""]))[0]
        if not coords:
            matches = re.findall(r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)", unquote(url.path))
            if len(matches) == 1:
                coords = ",".join(matches[0])
    else:
        coords = ""
    match = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*", coords)
    if not match:
        raise Problem("This link has no exact pin. Open the map, select the pin, and copy the full URL.")
    lat, lon = (float(s) for s in match.groups())
    if not -90 <= lat <= 90 or not -180 <= lon <= 180 or (lat, lon) == (0, 0):
        raise Problem("Choose a valid public pickup pin.")
    return round(lat, 5), round(lon, 5)


def grab_link(value):
    value = words(value, 1000, "a Grab group-order link")
    if re.search(r"[\x00-\x20\x7f\\]", value):
        raise Problem("Paste the HTTPS link copied from Grab.")
    try:
        url = urlsplit(value)
        valid = (url.scheme == "https" and url.netloc.lower() in
                 {"r.grab.com", "food.grab.com", "grb.to", "grab.onelink.me"}
                 and url.path not in ("", "/")) or (url.scheme == "https" and url.netloc.lower() == "app.grab.com"
                 and re.fullmatch(r"/s/[A-Za-z0-9_-]+/?", url.path) is not None)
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


MYT = timezone(timedelta(hours=8))


def meeting_schedule(payload, now, minutes):
    raw = payload.get("meetAt")
    if raw is None:
        slot = payload.get("slot")
        if not isinstance(slot, str) or slot not in WINDOWS:
            raise Problem("Choose a meal date and time.")
        return slot, None, now + minutes * 60
    if not isinstance(raw, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", raw):
        raise Problem("Choose a valid meal date and time (MYT).")
    try:
        meet_at = int(datetime.fromisoformat(raw).replace(tzinfo=MYT).timestamp())
    except (ValueError, OverflowError, OSError):
        raise Problem("Choose a valid meal date and time (MYT).") from None
    if meet_at <= now:
        raise Problem("Choose a meal time in the future (MYT).")
    return "custom", meet_at, min(meet_at, now + minutes * 60)


def solo_available(row, now):
    if row["mode"] != "official" or row["done"]:
        return False
    meal_time = row["meet_at"]
    return now < meal_time if meal_time is not None else now <= row["closes"] + 86400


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
        slot, meet_at, closes = meeting_schedule(payload, now, minutes)
        lat, lon = public_point(payload)
        gid = secrets.token_urlsafe(9)
        db.execute("""INSERT INTO groups(id,host,zone,slot,pickup,closes,capacity,options,pickup_lat,pickup_lon,mode,restaurant,restaurant_link,neighbourhood,meet_at)
                      VALUES(?,?,'public',?,?,?,?,?,?,?,'official',?,?,?,?)""",
                   (gid, person, slot, pickup, closes, cap, json.dumps(dishes), lat, lon, restaurant, url, neighbourhood, meet_at))
        return {"id": gid}
    if path == "/api/solo" and method == "POST":
        budget, avoid = preferences(payload, optional_budget=True)
        gid = payload.get("group")
        if not isinstance(gid, str):
            raise Problem("Select a mystery lunch menu.")
        row = db.execute("SELECT * FROM groups WHERE id=? AND mode='official'", (gid,)).fetchone()
        if row is None or not solo_available(row, now):
            raise Problem("That menu isn’t available for solo lunch now.", 409)
        eligible = suitable(json.loads(row["options"]), budget, avoid)
        if not eligible:
            raise Problem("No verified dish on this menu matches your preferences.", 409)
        return {"dish": secrets.choice(eligible), "restaurant": row["restaurant"], "restaurantLink": None if os.getenv("LUNCHMATCH_DEMO") == "1" else row["restaurant_link"]}
    return None


def group_view(row, people, person, now, feedback=False, meal=None):
    mine = next((m for m in people if m["person"] == person), None)
    joined = mine is not None
    meet_at = row["meet_at"]
    if meet_at is not None:
        date = datetime.fromtimestamp(meet_at, MYT).date()
    elif row["slot"] == "unscheduled":
        date = None
    else:
        clock = datetime.fromtimestamp(row["closes"], MYT)
        end_hour, end_min = map(int, re.findall(r"\d{2}", WINDOWS[row["slot"]])[-2:])
        date = clock.date() + timedelta(days=int((clock.hour, clock.minute) >= (end_hour, end_min)))
    options = json.loads(row["options"])
    limits = [m["budget"] for m in people]
    restrictions = set().union(*(json.loads(m["avoid"]) for m in people))
    feasible = [i for i, o in enumerate(options) if limits and o["price"] is not None and o["price"] <= min(limits)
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
        "mode": mode, "lunchDate": date.isoformat() if date else None, "meetAt": meet_at, "myPreferences": {"budget": mine["budget"], "avoid": json.loads(mine["avoid"])} if mine else None, "restaurant": {"name": row["restaurant"], "price": options[0]["price"]} if mode == "regular" or mode == "official" and state != "open" and (joined or host) else None,
        "meal": meal, "neighbourhood": row["neighbourhood"], "soloAvailable": solo_available(row, now),
        "id": row["id"], "zone": row["zone"], "slot": row["slot"], "pickup": row["pickup"],
        "areaPoint": {"lat": row["pickup_lat"], "lon": row["pickup_lon"]} if row["pickup_lat"] is not None and row["pickup_lon"] is not None else None,
        "pickupPin": {"lat": row["nav_lat"], "lon": row["nav_lon"]} if row["nav_lat"] is not None and row["nav_lon"] is not None else None,
        "closes": row["closes"], "capacity": row["capacity"], "count": len(people),
        "optionCount": len(options), "state": state, "joined": joined, "host": row["host"] == person,
        "choice": options[choice] if joined and choice is not None else None,
        "fits": len(feasible) if joined else None,
        "link": row["link"] if os.getenv("LUNCHMATCH_DEMO") != "1" and state in ("handoff", "finished") and (host or joined and (mode != "official" or meal is not None)) else None,
        "savedInvite": mode == "regular" and host and bool(row["restaurant_link"]) and not row["link"],
        "orderStep": ("arrived" if row["arrived_at"] is not None else "ready" if state == "handoff" else "waiting")
                     if (host or joined and (mode != "official" or not row["outcome"] or meal is not None))
                     and (state in ("open","matched","handoff") or (state == "closed" and len(people) >= 2)
                          or (state == "finished" and row["arrived_at"] is not None)) else None,
        "feedbackSent": feedback, "endReason": ("ended" if row["link"] else "cancelled") if row["done"] else None,
        "canLeave": joined and not host and (state == "open" or mode == "legacy" and state == "matched" and now < row["closes"]),
    }, feasible


def save_nickname(db, gid, person, value):
    if value not in (None, ""):
        name = words(value, 32, "a nickname")
        db.execute("INSERT OR REPLACE INTO group_names VALUES(?,?,?)", (gid, person, name))


def chat_peer(gid, person):
    return hashlib.sha256((gid + ":" + person).encode()).hexdigest()[:24]


def group_roster(db, gid, host, people, person):
    names = {r["person"]: r["nickname"] for r in db.execute(
        "SELECT person,nickname FROM group_names WHERE group_id=?", (gid,))}
    roster = {}
    for i, uid in enumerate([host] + [m["person"] for m in people if m["person"] != host]):
        is_host = uid == host
        roster[uid] = {"name": names.get(uid) or ("Host" if is_host else f"Member {i}"),
                       "host": is_host, "you": uid == person,
                       "chat": chat_peer(gid, uid) if uid != person and (is_host or person == host) else None}
    return roster


def group_chat(db, row, people, person, peer, method, payload, now):
    host, gid = row["host"], row["id"]
    if person != host and not any(m["person"] == person for m in people):
        raise Problem("Join the group to use chat.", 403)
    roster = group_roster(db, gid, host, people, person)
    other = next((uid for uid, entry in roster.items() if entry["chat"] == peer and peer), None)
    if other is None:
        raise Problem("This chat is not available.", 403)
    member = other if person == host else person
    if method == "POST":
        if row["done"]:
            raise Problem("This group has ended.", 409)
        message = words(payload.get("message"), 400, "a message")
        recent = db.execute("SELECT COUNT(*) FROM group_messages WHERE sender=? AND sent_at>?",
                            (person, now - 60)).fetchone()[0]
        count = db.execute("SELECT COUNT(*) FROM group_messages WHERE group_id=? AND member=?",
                           (gid, member)).fetchone()[0]
        if recent >= 12 or count >= 200:
            raise Problem("Message limit reached. Please wait.", 429)
        db.execute("INSERT INTO group_messages(group_id,member,sender,message,sent_at) VALUES(?,?,?,?,?)",
                   (gid, member, person, message, now))
    messages = db.execute("SELECT id,sender,message,sent_at FROM group_messages WHERE group_id=? AND member=? ORDER BY id",
                          (gid, member)).fetchall()
    return {"name": roster[other]["name"], "closed": bool(row["done"]),
            "messages": [{"id": m["id"], "you": m["sender"] == person, "text": m["message"],
                          "sentAt": m["sent_at"]} for m in messages]}


def api(db, path, method, person, payload, now):
    if path.startswith("/api/pilot"):
        if os.getenv("LUNCHMATCH_ENABLE_BOX_PILOT") != "1":
            raise Problem("Box pilot is not open.", 404)
        return pilot_box.api(db, path, method, person, payload, now)
    if path == "/api/config" and method == "GET":
        return {"zones": ZONES, "windows": WINDOWS, "tags": sorted(TAGS), "demo": os.getenv("LUNCHMATCH_DEMO") == "1",
                "boxPilot": os.getenv("LUNCHMATCH_ENABLE_BOX_PILOT") == "1",
                "lunchIntent": os.getenv("LUNCHMATCH_ENABLE_LUNCH_INTENT") == "1"}
    if path == "/api/intent" and method in ("GET", "POST", "DELETE"):
        if os.getenv("LUNCHMATCH_ENABLE_LUNCH_INTENT") != "1":
            raise Problem("Lunch intent is not open.", 404)
        if method != "GET":
            db.execute("DELETE FROM lunch_intents WHERE expires<=?", (now,))
        if method == "POST":
            zone, slot = payload.get("zone"), payload.get("slot")
            if zone not in ZONES or slot not in WINDOWS:
                raise Problem("Choose a campus area and lunch time.")
            budget, avoid = preferences(payload)
            existing = db.execute("SELECT expires FROM lunch_intents WHERE person=?", (person,)).fetchone()
            if existing and existing["expires"] > now and payload.get("replace") is not True:
                raise Problem("Update or remove your current lunch intent first.", 409)
            db.execute("INSERT OR REPLACE INTO lunch_intents VALUES(?,?,?,?,?,?)",
                       (person, zone, slot, budget, json.dumps(avoid), now + 2 * 3600))
        elif method == "DELETE":
            db.execute("DELETE FROM lunch_intents WHERE person=?", (person,))
        row = db.execute("SELECT * FROM lunch_intents WHERE person=? AND expires>?", (person, now)).fetchone()
        if not row:
            return {"intent": None, "similarCount": 0}
        count = db.execute("""SELECT COUNT(*) FROM lunch_intents
            WHERE person<>? AND zone=? AND slot=? AND expires>?""",
            (person, row["zone"], row["slot"], now)).fetchone()[0]
        return {"intent": {"zone": row["zone"], "slot": row["slot"],
                           "budget": row["budget"], "avoid": json.loads(row["avoid"]),
                           "expires": row["expires"]}, "similarCount": count}
    handled = official_routes(db, path, method, person, payload, now)
    if handled is not None:
        return handled
    if path == "/api/groups" and method == "POST":
        zone = payload.get("zone")
        zone = zone if isinstance(zone, str) and zone in ZONES else "public"
        lat, lon = public_point(payload)
        mode = "regular" if payload.get("mode") == "regular" else "legacy"
        invite = grab_link(payload["grabInvite"]) if mode == "regular" and "grabInvite" in payload else None
        mins = bounded(payload.get("minutes", 20 if invite else None), 5, 120, "Joining time")
        cap = bounded(payload.get("capacity", 4 if invite else None), 2, 10, "Group size")
        if invite and "slot" not in payload and "meetAt" not in payload:
            slot, meet_at, closes = "unscheduled", None, now + mins * 60
        else:
            slot, meet_at, closes = meeting_schedule(payload, now, mins)
        budget, avoid = (200, []) if invite else preferences(payload)
        nav_lat, nav_lon = None, None
        if invite and "pickupMap" not in payload:
            place = selected_place(payload.get("pickupPlace"), person, now)
            pickup, nav_lat, nav_lon = place["address"], place["lat"], place["lon"]
        else:
            pickup = words(payload.get("pickup"), 180 if invite else 100, "a public pickup address")
            if invite:
                if len(pickup) < 14 or ("," not in pickup and not re.search(r"\b\d{5}\b", pickup)):
                    raise Problem("Enter the full public address, including street and town or postcode.")
                nav_lat, nav_lon = map_pickup(payload.get("pickupMap"))
        if nav_lat is not None:
            lat, lon = round(nav_lat, 2), round(nav_lon, 2)
        entries = payload.get("options")
        if not isinstance(entries, list) or not 1 <= len(entries) <= 5 or any(not isinstance(o, dict) for o in entries):
            raise Problem("Add one to five restaurants.")
        options = [{"name": words(o.get("name"), 120 if invite else 80, "a restaurant name"),
                    "price": None if invite else bounded(o.get("price"), 5, 200, "Estimated meal price"),
                    "checked": o.get("checked") is True,
                    "contains": tags(o.get("contains", []))} for o in entries]
        if mode == "regular" and len(options) != 1:
            raise Problem("Choose one restaurant for a regular group.")
        neighbourhood = words(payload.get("neighbourhood"), 80, "a neighbourhood") if payload.get("neighbourhood") else None
        gid = secrets.token_urlsafe(9)
        db.execute("INSERT INTO groups(id,host,zone,slot,pickup,closes,capacity,options,pickup_lat,pickup_lon,mode,restaurant,neighbourhood,meet_at,restaurant_link,nav_lat,nav_lon) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (gid, person, zone, slot, pickup, closes, cap, json.dumps(options), lat, lon, mode, options[0]["name"] if mode == "regular" else None, neighbourhood, meet_at, invite, nav_lat, nav_lon))
        db.execute("INSERT INTO members VALUES(?,?,?,?)", (gid, person, budget, json.dumps(avoid)))
        save_nickname(db, gid, person, payload.get("nickname"))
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
    if len(parts) not in (4, 5, 6) or parts[1:3] != ["api", "groups"] or not SKU.fullmatch(parts[3]):
        raise Problem("Page not found.", 404)
    gid = parts[3]
    row = db.execute("SELECT * FROM groups WHERE id=?", (gid,)).fetchone()
    if row is None:
        raise Problem("This lunch group could not be found.", 404)
    people = db.execute("SELECT * FROM members WHERE group_id=?", (gid,)).fetchall()
    sent = db.execute("SELECT 1 FROM feedback WHERE group_id=? AND person=?", (gid, person)).fetchone() is not None
    pick = db.execute("SELECT dish FROM meal_picks WHERE group_id=? AND person=?", (gid, person)).fetchone()
    view, feasible = group_view(row, people, person, now, sent, json.loads(pick["dish"]) if pick else None)
    if len(parts) == 6 and parts[4] == "chat" and method in ("GET", "POST"):
        return group_chat(db, row, people, person, parts[5], method, payload, now)
    if len(parts) == 4 and method == "GET":
        if view["host"] or view["joined"]:
            view["members"] = list(group_roster(db, gid, row["host"], people, person).values())
        return view
    if len(parts) != 5 or method != "POST":
        raise Problem("Page not found.", 404)
    action = parts[4]
    if action == "join":
        budget, avoid = (200, []) if row["mode"] == "regular" and row["restaurant_link"] else preferences(payload, optional_budget=True)
        if view["state"] != "open":
            raise Problem("This group is no longer accepting members.", 409)
        if row["mode"] == "official" and view["host"]:
            raise Problem("Organizers run the group; use the solo option to try a dish.", 409)
        if row["mode"] == "regular" and view["restaurant"]["price"] is not None and budget < view["restaurant"]["price"]:
            raise Problem("This restaurant’s meal estimate is above your budget.", 409)
        if row["mode"] == "official" and not suitable(json.loads(row["options"]), budget, avoid):
            raise Problem("No verified dish matches your preferences.", 409)
        if not view["joined"]:
            if view["count"] >= view["capacity"]:
                raise Problem("This lunch group is full.", 409)
            db.execute("INSERT INTO members VALUES(?,?,?,?)", (gid, person, budget, json.dumps(avoid)))
            save_nickname(db, gid, person, payload.get("nickname"))
        elif row["mode"] == "official":
            db.execute("UPDATE members SET budget=?, avoid=? WHERE group_id=? AND person=?", (budget, json.dumps(avoid), gid, person))
    elif action == "leave":
        if not view["canLeave"]:
            raise Problem("You can only leave an open group. Hosts can close theirs.", 409)
        db.execute("DELETE FROM members WHERE group_id=? AND person=?", (gid, person))
        if row["mode"] == "legacy" and view["state"] == "matched" and len(people) == 2:
            db.execute("UPDATE groups SET choice=NULL WHERE id=?", (gid,))
    elif action == "feedback":
        if not view["joined"] or view["state"] != "finished" or row["link"] is None:
            raise Problem("Feedback opens after the host ends the lunch.", 409)
        if type(payload.get("again")) is not bool:
            raise Problem("Choose whether you'd use MealMatch again.")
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
            if row["arrived_at"] is not None:
                raise Problem("Undo arrival before replacing the Grab link.", 409)
            regular = row["mode"] == "regular"
            min_members_ok = row["mode"] == "official" or len(people) >= 2
            if not min_members_ok or (view["state"] not in ("matched", "handoff") and not (regular and view["state"] in ("open", "closed"))):
                raise Problem("Wait for at least two people and a ready group before sharing a Grab link.", 409)
            if regular and view["state"] == "open" and len(people) < row["capacity"] and payload.get("closeJoining") is not True:
                raise Problem("Wait until joining closes, or choose Close joining and share now.", 409)
            saved_invite = row["restaurant_link"] if row["mode"] == "regular" and not row["link"] else None
            db.execute("UPDATE groups SET link=? WHERE id=?", (grab_link(payload.get("link") or saved_invite), gid))
        elif action == "arrival":
            if view["state"] != "handoff":
                raise Problem("Arrival can only be updated after sharing the Grab link and before ending the group.", 409)
            arrived = payload.get("arrived")
            if type(arrived) is not bool:
                raise Problem("Choose whether the meal has arrived.")
            if arrived and row["arrived_at"] is None:
                db.execute("UPDATE groups SET arrived_at=? WHERE id=?", (now, gid))
            elif not arrived:
                db.execute("UPDATE groups SET arrived_at=NULL WHERE id=?", (gid,))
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
        raw = b""
        if method == "POST":
            if env.get("CONTENT_TYPE", "").split(";")[0] != "application/json":
                raise Problem("Send JSON.")
            length = int(env.get("CONTENT_LENGTH") or 0)
            if not 1 <= length <= 16000:
                raise Problem("This request was too large or empty.")
            raw = env["wsgi.input"].read(length)
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise Problem("Send a JSON object.")
        now = int(time.time())
        if path == "/api/places" and method == "POST":
            result = search_places(payload, person, now)
        else:
            with closing(connect()) as db, db:
                db.execute("BEGIN IMMEDIATE" if method == "POST" or path.startswith("/api/groups") else "BEGIN")
                if path.startswith("/api/groups"):
                    resolve_official(db, now)
                result = pilot_box.webhook(db, raw, env.get("HTTP_STRIPE_SIGNATURE"), now) if path == "/api/pilot/webhook" and method == "POST" and os.getenv("LUNCHMATCH_ENABLE_BOX_PILOT") == "1" else api(db, path, method, person, payload, now)
    except (Problem, pilot_box.PilotError) as exc:
        code, result = exc.status, {"error": exc.message}
    except (ValueError, UnicodeError, TypeError):
        code, result = 400, {"error": "Check the values you entered."}
    messages = {200: "OK", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 409: "Conflict", 429: "Too Many Requests", 503: "Service Unavailable"}
    body = json.dumps(result).encode()
    start(f"{code} {messages[code]}", headers + [("Content-Type", "application/json"),
          ("Cache-Control", "no-store"), ("Content-Length", str(len(body)))])
    return [body]


if __name__ == "__main__":
    init_db()
    with make_server(os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8765")), application) as server:
        print(f"MealMatch running at http://{server.server_name}:{server.server_port}", flush=True)
        server.serve_forever()
