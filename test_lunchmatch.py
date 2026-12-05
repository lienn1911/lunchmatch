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
        self.assertTrue(self.req(p, self.member)["feedbackSent"])
        self.assertIsNone(self.req(p, self.member)["link"])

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
        self.assertFalse(self.req(p, self.host)["completedLunch"])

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
