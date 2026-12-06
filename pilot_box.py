"""Single-offer Mystery Box pilot with Stripe test checkout and verified webhooks."""
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class PilotError(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


TAGS = {"dairy", "egg", "fish", "gluten", "nuts", "shellfish", "soy"}
STATES = ("checkout", "paid", "ordering", "ready", "collected", "refund_due", "refunded", "expired")


def init(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS pilot_offers (
          id TEXT PRIMARY KEY, platform TEXT NOT NULL, restaurant TEXT NOT NULL,
          source_url TEXT NOT NULL, pickup TEXT NOT NULL, pickup_at INTEGER NOT NULL,
          closes INTEGER NOT NULL, price_cents INTEGER NOT NULL, capacity INTEGER NOT NULL,
          category TEXT NOT NULL, portion TEXT NOT NULL, ingredients TEXT NOT NULL,
          contact TEXT NOT NULL, policy TEXT NOT NULL, published INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS pilot_orders (
          id TEXT PRIMARY KEY, offer_id TEXT NOT NULL, person TEXT NOT NULL,
          avoid TEXT NOT NULL, state TEXT NOT NULL, session_id TEXT UNIQUE,
          checkout_url TEXT, created INTEGER NOT NULL, payment_intent TEXT
        );
        CREATE TABLE IF NOT EXISTS pilot_events (id TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS pilot_audit (
          order_id TEXT NOT NULL, state TEXT NOT NULL,
          reference TEXT NOT NULL, at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS pilot_order_offer ON pilot_orders(offer_id, state);
    """)


def validate_offer(data, now):
    if not isinstance(data, dict):
        raise PilotError("Offer must be an object.")
    def name(key, length):
        value = data.get(key)
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= length:
            raise PilotError(f"Enter {key} (up to {length} characters).")
        return value.strip()
    platform = name("platform", 20)
    if platform not in ("foodpanda", "ShopeeFood", "GrabFood"):
        raise PilotError("Choose one delivery platform.")
    source = name("source_url", 300)
    if not source.startswith("https://"):
        raise PilotError("Use an HTTPS restaurant link.")
    pickup_at, closes = data.get("pickup_at"), data.get("closes")
    if type(pickup_at) is not int or type(closes) is not int or not now + 1800 < closes < pickup_at <= now + 7 * 86400:
        raise PilotError("Set a future cutoff at least 30 minutes away and pickup within seven days.")
    price, capacity = data.get("price_cents"), data.get("capacity")
    if type(price) is not int or not 500 <= price <= 5000 or type(capacity) is not int or not 1 <= capacity <= 20:
        raise PilotError("Set a fixed RM5–50 price and 1–20 boxes.")
    ingredients = data.get("ingredients")
    if not isinstance(ingredients, list) or any(x not in TAGS for x in ingredients):
        raise PilotError("List only verified ingredient labels.")
    return (secrets.token_urlsafe(9), platform, name("restaurant", 80), source,
            name("pickup", 120), pickup_at, closes, price, capacity,
            name("category", 80), name("portion", 100),
            json.dumps(sorted(set(ingredients))), name("contact", 120),
            name("policy", 500), 0)


def active_offer(db, now):
    return db.execute("SELECT * FROM pilot_offers WHERE published=1 AND closes>? ORDER BY closes LIMIT 1", (now,)).fetchone()


def public_offer(row, now, db):
    held = db.execute("SELECT COUNT(*) FROM pilot_orders WHERE offer_id=? AND state IN ('checkout','paid','ordering','ready','collected','refund_due','refunded')", (row["id"],)).fetchone()[0]
    return {"id": row["id"], "platform": row["platform"], "restaurant": row["restaurant"],
            "pickup": row["pickup"], "pickupAt": row["pickup_at"], "closes": row["closes"],
            "priceCents": row["price_cents"], "remaining": max(0, row["capacity"] - held),
            "category": row["category"], "portion": row["portion"],
            "ingredients": json.loads(row["ingredients"]), "contact": row["contact"],
            "policy": row["policy"], "checkoutReady": bool(os.getenv("LUNCHMATCH_STRIPE_SECRET_KEY", "").startswith("sk_test_")
                                                       and os.getenv("LUNCHMATCH_STRIPE_WEBHOOK_SECRET", "").startswith("whsec_")
                                                       and os.getenv("LUNCHMATCH_PUBLIC_URL"))}


def stripe_session(order_id, offer, now):
    key = os.getenv("LUNCHMATCH_STRIPE_SECRET_KEY", "")
    public = os.getenv("LUNCHMATCH_PUBLIC_URL", "").rstrip("/")
    if not key.startswith("sk_test_") or not os.getenv("LUNCHMATCH_STRIPE_WEBHOOK_SECRET", "").startswith("whsec_"):
        raise PilotError("Test checkout is not configured.", 503)
    if not (public.startswith("https://") or public.startswith("http://127.0.0.1:") or public.startswith("http://localhost:")):
        raise PilotError("Configure a public HTTPS URL for checkout.", 503)
    fields = {
        "mode": "payment",
        "line_items[0][price_data][currency]": "myr",
        "line_items[0][price_data][unit_amount]": str(offer["price_cents"]),
        "line_items[0][price_data][product_data][name]": "MealMatch Mystery Box",
        "line_items[0][price_data][product_data][description]": offer["category"] + " · " + offer["portion"],
        "line_items[0][quantity]": "1",
        "client_reference_id": order_id,
        "metadata[order_id]": order_id,
        "success_url": public + "/#mystery/pilot",
        "cancel_url": public + "/#mystery/pilot",
        "expires_at": str(now + 1800),
    }
    request = Request("https://api.stripe.com/v1/checkout/sessions",
                      data=urlencode(fields).encode(),
                      headers={"Authorization": "Bearer " + key,
                               "Content-Type": "application/x-www-form-urlencoded",
                               "Idempotency-Key": "mealmatch-pilot-" + order_id},
                      method="POST")
    try:
        with urlopen(request, timeout=12) as response:
            result = json.load(response)
    except (HTTPError, URLError, ValueError):
        raise PilotError("Checkout is unavailable. No payment was taken.", 503) from None
    if not isinstance(result.get("id"), str) or not result["id"].startswith("cs_test_") or not isinstance(result.get("url"), str) or not result["url"].startswith("https://checkout.stripe.com/"):
        raise PilotError("Checkout returned an invalid session. No order was confirmed.", 503)
    return result["id"], result["url"]


def api(db, path, method, person, payload, now):
    if path == "/api/pilot" and method == "GET":
        offer = active_offer(db, now)
        order = db.execute("SELECT id,state,offer_id,created FROM pilot_orders WHERE person=? ORDER BY created DESC LIMIT 1", (person,)).fetchone()
        return {"offer": public_offer(offer, now, db) if offer else None,
                "order": dict(order) if order else None}
    if path == "/api/pilot/checkout" and method == "POST":
        offer = active_offer(db, now)
        if not offer or now + 1800 >= offer["closes"]:
            raise PilotError("This pilot is not taking orders.", 409)
        if payload.get("agree") is not True:
            raise PilotError("Read and accept the pilot terms before checkout.")
        avoid = payload.get("avoid", [])
        if not isinstance(avoid, list) or any(not isinstance(x, str) or x not in TAGS for x in avoid):
            raise PilotError("Choose valid ingredient labels.")
        if avoid:
            raise PilotError("This pilot cannot verify allergy or dietary exclusions. Please do not pay for this box.", 409)
        existing = db.execute("SELECT * FROM pilot_orders WHERE offer_id=? AND person=? ORDER BY created DESC LIMIT 1", (offer["id"], person)).fetchone()
        if existing:
            if existing["state"] == "checkout" and existing["checkout_url"]:
                return {"url": existing["checkout_url"], "orderId": existing["id"]}
            if existing["state"] != "expired":
                raise PilotError("You already have a box for this pilot.", 409)
        if public_offer(offer, now, db)["remaining"] == 0:
            raise PilotError("The pilot is full.", 409)
        order_id = secrets.token_urlsafe(9)
        session_id, url = stripe_session(order_id, offer, now)
        db.execute("""INSERT INTO pilot_orders(id,offer_id,person,avoid,state,session_id,checkout_url,created)
                      VALUES(?,?,?,?,'checkout',?,?,?)""",
                   (order_id, offer["id"], person, json.dumps([]), session_id, url, now))
        return {"url": url, "orderId": order_id}
    raise PilotError("Page not found.", 404)


def verify_event(raw, signature, now):
    secret = os.getenv("LUNCHMATCH_STRIPE_WEBHOOK_SECRET", "")
    if not secret.startswith("whsec_") or not isinstance(signature, str):
        raise PilotError("Invalid webhook signature.", 400)
    pieces = dict(piece.split("=", 1) for piece in signature.split(",") if "=" in piece)
    try:
        stamp = int(pieces["t"])
    except (KeyError, ValueError):
        raise PilotError("Invalid webhook signature.", 400) from None
    if abs(now - stamp) > 300:
        raise PilotError("Expired webhook signature.", 400)
    expected = hmac.new(secret.encode(), str(stamp).encode() + b"." + raw, hashlib.sha256).hexdigest()
    signatures = [part[3:] for part in signature.split(",") if part.startswith("v1=")]
    if not any(hmac.compare_digest(expected, candidate) for candidate in signatures):
        raise PilotError("Invalid webhook signature.", 400)
    try:
        event = json.loads(raw)
    except ValueError:
        raise PilotError("Invalid webhook payload.", 400) from None
    return event


def webhook(db, raw, signature, now):
    event = verify_event(raw, signature, now)
    eid = event.get("id")
    if not isinstance(eid, str) or not re.fullmatch(r"evt_[A-Za-z0-9_]+", eid):
        raise PilotError("Invalid webhook event.")
    if db.execute("SELECT 1 FROM pilot_events WHERE id=?", (eid,)).fetchone():
        return {"ok": True}
    kind = event.get("type")
    if kind in ("checkout.session.completed", "checkout.session.async_payment_succeeded", "checkout.session.expired"):
        session = event.get("data", {}).get("object", {})
        oid = session.get("metadata", {}).get("order_id")
        order = db.execute("SELECT * FROM pilot_orders WHERE id=? AND session_id=?", (oid, session.get("id"))).fetchone()
        if order:
            offer = db.execute("SELECT * FROM pilot_offers WHERE id=?", (order["offer_id"],)).fetchone()
            if kind == "checkout.session.expired":
                if order["state"] == "checkout":
                    db.execute("UPDATE pilot_orders SET state='expired' WHERE id=?", (oid,))
            elif (session.get("payment_status") == "paid" and session.get("currency") == "myr"
                  and session.get("amount_total") == offer["price_cents"] and session.get("livemode") is False
                  and order["state"] == "checkout"):
                db.execute("UPDATE pilot_orders SET state='paid',payment_intent=? WHERE id=?",
                           (session.get("payment_intent"), oid))
    db.execute("INSERT INTO pilot_events VALUES(?)", (eid,))
    return {"ok": True}
