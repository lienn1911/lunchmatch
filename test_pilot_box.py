import hashlib
import hmac
import json
import os
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pilot_box
import server


class MysteryBoxTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dbpath = str(Path(temp.name) / "pilot.sqlite3")
        self.dbpatch = patch.object(server, "DB", self.dbpath)
        self.dbpatch.start()
        self.addCleanup(self.dbpatch.stop)
        server.init_db()
        self.now = int(time.time())
        self.data = {
            "platform": "foodpanda", "restaurant": "Example campus kitchen",
            "source_url": "https://www.foodpanda.my/restaurant/example",
            "pickup": "Taylor's Lakeside campus public pickup point",
            "pickup_at": self.now + 7200, "closes": self.now + 3600,
            "price_cents": 2000, "capacity": 1,
            "category": "Rice meal", "portion": "One main meal",
            "ingredients": [], "contact": "pilot@example.test",
            "policy": "Refund if unavailable; no substitution without consent."
        }
        self.offer = pilot_box.validate_offer(self.data, self.now)
        with closing(server.connect()) as db, db:
            db.execute("INSERT INTO pilot_offers VALUES(" + ",".join("?" for _ in self.offer) + ")", self.offer)
            db.execute("UPDATE pilot_offers SET published=1 WHERE id=?", (self.offer[0],))

    def test_hidden_offer_requires_checkout_and_rejects_restrictions(self):
        with closing(server.connect()) as db, db:
            public = pilot_box.api(db, "/api/pilot", "GET", "a", {}, self.now)
            self.assertNotIn("source_url", public["offer"])
            self.assertEqual(public["offer"]["remaining"], 1)
            with self.assertRaises(pilot_box.PilotError):
                pilot_box.api(db, "/api/pilot/checkout", "POST", "a",
                              {"agree": True, "avoid": ["nuts"]}, self.now)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM pilot_orders").fetchone()[0], 0)

    def test_one_seat_verified_webhook_and_no_forged_payment(self):
        with patch.object(pilot_box, "stripe_session", side_effect=lambda oid, offer, now: ("cs_test_" + oid, "https://checkout.stripe.com/test")):
            with closing(server.connect()) as db, db:
                first = pilot_box.api(db, "/api/pilot/checkout", "POST", "a",
                                      {"agree": True, "avoid": []}, self.now)
                self.assertEqual(first["url"], "https://checkout.stripe.com/test")
                self.assertEqual(pilot_box.api(db, "/api/pilot", "GET", "a", {}, self.now)["order"]["state"], "checkout")
                with self.assertRaises(pilot_box.PilotError):
                    pilot_box.api(db, "/api/pilot/checkout", "POST", "b",
                                  {"agree": True, "avoid": []}, self.now)
                session = {"id": "cs_test_" + first["orderId"],
                           "metadata": {"order_id": first["orderId"]},
                           "payment_status": "paid", "currency": "myr",
                           "amount_total": 2000, "livemode": False,
                           "payment_intent": "pi_test"}
                raw = json.dumps({"id": "evt_test1", "type": "checkout.session.completed",
                                  "data": {"object": session}}).encode()
                with patch.dict(os.environ, {"LUNCHMATCH_STRIPE_WEBHOOK_SECRET": "whsec_test"}):
                    signature = hmac.new(b"whsec_test", str(self.now).encode() + b"." + raw, hashlib.sha256).hexdigest()
                    header = f"t={self.now},v1={signature}"
                    with self.assertRaises(pilot_box.PilotError):
                        pilot_box.webhook(db, raw, "t=0,v1=bad", self.now)
                    self.assertEqual(pilot_box.api(db, "/api/pilot", "GET", "a", {}, self.now)["order"]["state"], "checkout")
                    pilot_box.webhook(db, raw, header, self.now)
                    pilot_box.webhook(db, raw, header, self.now)
                self.assertEqual(pilot_box.api(db, "/api/pilot", "GET", "a", {}, self.now)["order"]["state"], "paid")
                self.assertEqual(db.execute("SELECT COUNT(*) FROM pilot_events").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
