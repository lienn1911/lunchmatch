import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(patch.stopall)
        patch.object(server, "DB", str(Path(self.tmp.name) / "test.sqlite3")).start()
        self.now = 1_800_000_000
        patch.object(server.time, "time", lambda: self.now).start()
        server.init_db()
        self.host, self.member, self.other = ["lm_session=" + char * 43 for char in "abc"]

    def req(self, path, who, data=None, status=200):
        query = json.dumps(data).encode() if data is not None else b""
        env = {"PATH_INFO": "/api/" + path, "REQUEST_METHOD": "POST" if data is not None else "GET",
               "wsgi.input": io.BytesIO(query), "CONTENT_LENGTH": str(len(query)),
               "CONTENT_TYPE": "application/json", "HTTP_COOKIE": who}
        response = []
        body = next(iter(server.application(env, lambda status, headers: response.append(status))))
        self.assertEqual(int(response[0].split()[0]), status, body)
        return json.loads(body)

    def create(self, options=None):
        return "groups/" + self.req("groups", self.host, {
            "zone": "lakeside", "slot": "noon", "minutes": 20, "capacity": 2,
            "pickup": "Campus entrance", "budget": 25, "avoid": [],
            "options": options or [{"name": "Demo Rice", "price": 15, "checked": True, "contains": []}]
        })["id"]

    def join(self, path, who, budget=20, avoid=None, status=200):
        return self.req(path + "/join", who, {"budget": budget, "avoid": avoid or []}, status)


    def test_custom_breakfast_and_dinner(self):
        from datetime import datetime, timedelta, timezone

        myt = timezone(timedelta(hours=8))
        tomorrow = datetime.fromtimestamp(self.now, myt).date() + timedelta(days=1)
        data = {"mode": "regular", "minutes": 20, "capacity": 4, "pickup": "Public library",
                "neighbourhood": "Example area", "budget": 20, "avoid": [],
                "options": [{"name": "Example Kitchen", "price": 12, "contains": []}]}
        for hm in ("08:37", "19:42"):
            local = f"{tomorrow.isoformat()}T{hm}"
            gid = self.req("groups", self.host, {**data, "meetAt": local})["id"]
            view = self.req("groups/" + gid, self.other)
            self.assertEqual(view["meetAt"], int(datetime.fromisoformat(local).replace(tzinfo=myt).timestamp()))
            self.assertEqual(view["lunchDate"], tomorrow.isoformat())
            self.assertEqual(view["closes"], self.now + 20 * 60)
        self.req("groups", self.host, {**data, "meetAt": "2000-01-01T18:00"}, 400)
        self.req("groups", self.host, {**data, "meetAt": "2027-01-01T25:77"}, 400)



    def test_grab_invite_create_and_member_handoff(self):
        invite = "https://app.grab.com/s/TestOnly"
        data = {"mode": "regular", "slot": "noon", "minutes": 20, "capacity": 4,
                "pickup": "Public library, Example Road, 47500 Subang Jaya", "grabInvite": invite,
                "pickupMap": "https://www.google.com/maps/search/?api=1&query=3.07532,101.58921",
                "options": [{"name": "Example Kitchen - Test Branch [Non-Halal]"}]}
        for invalid in ("https://app.grab.com.evil.test/s/TestOnly",
                        "https://app.grab.com/not-an-invite", "http://app.grab.com/s/TestOnly"):
            self.req("groups", self.host, {**data, "grabInvite": invalid}, 400)
        self.req("groups", self.host, {**data, "pickup": "Emerald West"}, 400)
        self.req("groups", self.host, {**data, "pickupMap": "https://www.google.com/maps/@3.07532,101.58921,15z"}, 400)
        self.req("groups", self.host, {**data, "pickupMap": "https://waze.com.evil.test/ul?ll=3.07532,101.58921"}, 400)
        p = "groups/" + self.req("groups", self.host, data)["id"]
        self.assertTrue(self.req(p, self.host)["savedInvite"])
        self.assertEqual(self.req(p, self.host)["pickupPin"], {"lat": 3.07532, "lon": 101.58921})
        self.assertEqual(self.req(p, self.host)["areaPoint"], {"lat": 3.08, "lon": 101.59})
        public = self.req(p, self.other)
        default_id = self.req("groups", self.host, {k: v for k, v in data.items()
                                                   if k not in ("slot", "minutes", "capacity")})["id"]
        defaults = self.req("groups/" + default_id, self.other)
        self.assertEqual(defaults["capacity"], 4)
        self.assertEqual(defaults["closes"], self.now + 1200)
        self.assertIsNone(defaults["meetAt"])
        self.assertIsNone(defaults["lunchDate"])
        self.assertNotIn(invite, json.dumps(public))
        self.assertIsNone(public["restaurant"]["price"])
        self.req(p + "/link", self.host, {}, 409)
        self.req(p + "/join", self.member, {})
        self.req(p + "/link", self.member, {}, 403)
        self.assertIsNone(self.req(p, self.member)["link"])
        self.req(p + "/link", self.host, {}, 409)
        self.req(p + "/link", self.host, {"closeJoining": "true"}, 409)
        self.assertTrue(self.req(p, self.member)["canLeave"])
        self.req(p + "/link", self.host, {"closeJoining": True})
        self.assertFalse(self.req(p, self.member)["canLeave"])
        self.assertEqual(self.req(p, self.member)["link"], invite)
        self.assertIsNone(self.req(p, self.other)["link"])


    def test_private_group_roster_and_chat(self):
        p = self.create()
        self.req(p + "/join", self.member, {"budget": 25, "nickname": "Mina"})
        self.assertNotIn("members", self.req(p, self.other))
        host = self.req(p, self.host)["members"]
        member = self.req(p, self.member)["members"]
        self.assertEqual([entry["name"] for entry in host], ["Host", "Mina"])
        self.assertNotIn("b" * 43, json.dumps(host))
        host_chat = p + "/chat/" + host[1]["chat"]
        member_chat = p + "/chat/" + member[0]["chat"]
        self.req(host_chat, self.other, status=403)
        self.req(member_chat, self.host, status=403)
        self.req(host_chat, self.host, {"message": "Pickup is by the entrance."})
        inbox = self.req(member_chat, self.member)["messages"]
        self.assertEqual(inbox[0]["text"], "Pickup is by the entrance.")
        self.assertFalse(inbox[0]["you"])
        self.req(member_chat, self.member, {"message": "See you there."})
        self.assertEqual(len(self.req(host_chat, self.host)["messages"]), 2)
        self.join(p, self.other, status=409)
        for i in range(11):
            self.req(host_chat, self.host, {"message": str(i)})
        self.req(host_chat, self.host, {"message": "Rate limit"}, 429)
        self.req(p + "/leave", self.member, {})
        self.req(member_chat, self.member, status=403)
        self.req(host_chat, self.host, status=403)


    def test_pickup_address_suggestion_binds_address_and_pin_to_session(self):
        example = {"name": "Library", "address": "Library, Sample Road, Subang Jaya", "lat": 3.07532, "lon": 101.58921}
        with patch.object(server, "photon_places", return_value=[example]), patch.object(server, "PLACE_NEXT_REQUEST", 0):
            result = self.req("places", self.host, {"query": "Library test fixture"})
        token = result["places"][0]["token"]
        order = {"mode": "regular", "grabInvite": "https://app.grab.com/s/TestOnly",
                 "options": [{"name": "Sample Kitchen"}], "pickupPlace": token, "pickup": "Wrong address"}
        self.req("groups", self.other, order, 400)
        self.req("groups", self.host, {**order, "pickupPlace": "not-selected"}, 400)
        gid = self.req("groups", self.host, order)["id"]
        view = self.req("groups/" + gid, self.host)
        self.assertEqual(view["pickup"], example["address"])
        self.assertEqual(view["pickupPin"], {"lat": example["lat"], "lon": example["lon"]})
        self.now += 901
        self.req("groups", self.host, order, 400)

    def test_two_members_and_host_only_handoff(self):
        p = self.create()
        self.req(p + "/reveal", self.host, {}, 409)
        self.join(p, self.member)
        self.join(p, self.member)
        self.join(p, self.other, status=409)
        self.assertEqual(self.req(p, self.host)["count"], 2)
        self.req(p + "/reveal", self.member, {}, 403)
        self.req(p + "/reveal", self.host, {})
        self.assertIsNone(self.req(p, self.other)["choice"])
        self.assertEqual(self.req(p, self.member)["choice"]["name"], "Demo Rice")
        self.req(p + "/link", self.host, {"link": "https://r.grab.com.evil.test/order"}, 400)
        self.req(p + "/link", self.member, {"link": "https://r.grab.com/demo"}, 403)
        self.req(p + "/link", self.host, {"link": "https://r.grab.com/demo"})
        self.assertEqual(self.req(p, self.member)["link"], "https://r.grab.com/demo")
        self.assertIsNone(self.req(p, self.other)["link"])
        f = {"minutes": 16, "saved": 0, "again": True}
        self.req(p + "/feedback", self.member, f, 409)
        self.req(p + "/finish", self.host, {})
        self.req(p + "/feedback", self.member, f)
        finished = self.req(p, self.member)
        self.assertTrue(finished["feedbackSent"])
        self.assertEqual(finished["endReason"], "ended")
        self.assertEqual(finished["link"], "https://r.grab.com/demo")
        self.assertIsNone(self.req(p, self.other)["link"])

    def test_budget_and_ingredient_conflicts(self):
        p = self.create([{"name":"Unknown ingredients","price":12,"checked":False,"contains":[]},
                         {"name":"Contains nuts","price":12,"checked":True,"contains":["nuts"]},
                         {"name":"Too expensive","price":21,"checked":True,"contains":[]}])
        self.join(p, self.member, avoid=["nuts"])
        self.assertEqual(self.req(p, self.host)["fits"],0)
        self.req(p + "/reveal", self.host, {}, 409)

    def test_leave_cutoff_and_cancellation(self):
        p = self.create()
        self.join(p, self.member)
        self.req(p + "/leave", self.member, {})
        self.assertEqual(self.req(p, self.host)["count"],1)
        self.now += 1201
        self.join(p, self.member, status=409)
        self.assertEqual(self.req(p, self.host)["state"], "closed")
        self.req(p + "/cancel", self.host, {})
        cancelled = self.req(p, self.host)
        self.assertEqual(cancelled["endReason"], "cancelled")
        self.assertIsNone(cancelled["link"])

    def test_legacy_member_leaving_before_handoff_reopens_matching(self):
        p = self.create()
        self.join(p, self.member)
        self.req(p + "/reveal", self.host, {})
        self.assertTrue(self.req(p, self.member)["canLeave"])
        self.req(p + "/leave", self.member, {})
        self.assertEqual(self.req(p, self.host)["state"], "open")
        self.req(p + "/link", self.host, {"link": "https://r.grab.com/demo"}, 409)
        self.join(p, self.other)
        self.req(p + "/reveal", self.host, {})
        self.req(p + "/link", self.host, {"link": "https://r.grab.com/demo"})
        self.assertEqual(self.req(p, self.other)["state"], "handoff")

    def test_regular_handoff_at_capacity_or_cutoff_needs_no_override(self):
        for cap in (2, 4):
            p = "groups/" + self.req("groups", self.host, {
                "mode": "regular", "slot": "noon", "minutes": 20, "capacity": cap,
                "pickup": "Campus entrance", "budget": 25, "avoid": [],
                "options": [{"name": "Demo Rice", "price": 15, "checked": True, "contains": []}],
            })["id"]
            self.join(p, self.member)
            if cap == 4:
                self.now = self.req(p, self.host)["closes"]
                self.join(p, self.other, status=409)
            self.req(p + "/link", self.host, {"link": "https://r.grab.com/demo"})
            self.assertEqual(self.req(p, self.member)["state"], "handoff")

    def test_public_group_is_not_campus_bound(self):
        payload = {"slot": "noon", "minutes": 20, "capacity": 4,
                   "pickup": "Public library entrance", "budget": 25,
                   "options": [{"name": "Demo lunch", "price": 15}]}
        place = self.req("groups", self.host, {**payload, "point": {"lat": 5.42123, "lon": 100.33456}})
        row = self.req("groups/"+place["id"], self.other)
        self.assertEqual(row["zone"], "public")
        self.assertEqual(row["areaPoint"], {"lat": 5.42, "lon": 100.33})
        self.req("groups", self.host, {**payload, "point": {"lat": 91, "lon": 0}}, 400)
        text_only = self.req("groups", self.host, payload)
        self.assertIsNone(self.req("groups/"+text_only["id"], self.other)["areaPoint"])

    def test_invalid_preferences(self):
        p = self.create()
        self.join(p, self.member, budget=0, status=400)
        self.join(p, self.member, avoid=["unknown"], status=400)
        self.assertEqual(self.req(p, self.host)["count"],1)
