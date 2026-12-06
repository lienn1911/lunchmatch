from unittest.mock import patch
import unittest
import test_lunchmatch as base

class PilotTest(unittest.TestCase):
    setUp = base.FlowTest.setUp
    req = base.FlowTest.req
    join = base.FlowTest.join
    def make_official(self, **overrides):
        with patch.dict("os.environ", {"LUNCHMATCH_ORGANIZER_KEY":"test-key"}):
            p={"key":"test-key","restaurant":"Demo Kitchen","pickup":"Public cafe entrance",
               "neighbourhood":"George Town","minutes":5,"capacity":5,"slot":"noon",
               "restaurantLink":"https://food.grab.com/demo-kitchen",
               "dishes":[{"name":"Chicken rice","price":15,"checked":True,"contains":["soy"]},
                         {"name":"Vegetable rice","price":19,"checked":True,"contains":[]},
                         {"name":"Unknown item","price":5,"checked":False,"contains":[]}]}
            self.req("official",self.other,{**p,"key":"wrong"},403)
            return self.req("official",self.host,{**p, **overrides})["id"]

    def test_official_per_person_solo_link_privacy(self):
        gid=self.make_official()
        p="groups/"+gid
        self.assertEqual(self.req(p,self.other)["mode"],"official")
        self.assertIsNone(self.req(p,self.other)["restaurant"])
        self.req("solo",self.member,{"group":gid,"budget":15,"avoid":["soy"]},409)
        s=self.req("solo",self.member,{"group":gid,"budget":20,"avoid":["soy"]})
        self.assertEqual(s["dish"]["name"],"Vegetable rice")
        self.join(p,self.member,budget=15)
        self.join(p,self.other,budget=20,avoid=["soy"])
        self.req(p+"/link",self.host,{"link":"https://r.grab.com/demo"},409)
        self.now+=301
        self.assertEqual(self.req(p,self.member)["meal"]["name"],"Chicken rice")
        self.assertEqual(self.req(p,self.other)["meal"]["name"],"Vegetable rice")
        self.assertIsNone(self.req(p,"lm_session="+"d"*43)["meal"])
        self.req(p+"/link",self.host,{"link":"https://r.grab.com/demo"})
        self.assertEqual(self.req(p,self.member)["link"],"https://r.grab.com/demo")

    def test_unformed_lunch_has_solo_but_no_group_link(self):
        gid=self.make_official()
        p="groups/"+gid
        self.join(p,self.member)
        self.now+=301
        g=self.req(p,self.member)
        self.assertEqual(g["state"],"not_formed")
        self.assertTrue(g["soloAvailable"])
        self.assertIsNone(g["link"])

    def test_regular_restaurant_and_handoff_without_reveal(self):
        gid=self.req("groups",self.host,{"mode":"regular","slot":"noon","pickup":"Library",
            "neighbourhood":"George Town","minutes":5,"capacity":4,"budget":20,
            "options":[{"name":"Demo Café","price":15}]})["id"]
        p="groups/"+gid
        self.assertEqual(self.req(p,self.member)["restaurant"]["name"],"Demo Café")
        self.join(p,self.member,budget=12,status=409)
        self.req(p+"/join",self.member,{"nickname":"Demo member"})
        self.req(p+"/reveal",self.host,{},409)
        self.req(p+"/link",self.host,{"link":"https://r.grab.com/demo","closeJoining":True})
        self.assertEqual(self.req(p,self.member)["link"],"https://r.grab.com/demo")


    def test_list_keeps_older_group_when_over_one_hundred(self):
        payload={"mode":"regular","slot":"noon","pickup":"Near library","neighbourhood":"Example neighbourhood",
                 "minutes":5,"capacity":4,"budget":20,"options":[{"name":"Demo Café","price":15}]}
        near=self.req("groups",self.host,payload)["id"]
        for i in range(101):
            self.req("groups",self.host,{**payload,"minutes":30,"pickup":f"Other spot {i}"})
        rows=self.req("groups",self.member)["groups"]
        self.assertIn(near,{g["id"] for g in rows})

    def test_solo_needs_no_budget_and_expires_at_meal_time(self):
        from datetime import datetime
        from server import MYT
        meal = datetime.fromtimestamp(self.now + 3600, MYT).strftime("%Y-%m-%dT%H:%M")
        gid = self.make_official(meetAt=meal)
        path = "groups/" + gid
        self.assertTrue(self.req(path,self.member)["soloAvailable"])
        picked = self.req("solo",self.member,{"group":gid,"avoid":["soy"]})
        self.assertEqual(picked["dish"]["name"],"Vegetable rice")
        self.req(path+"/join",self.member,{"avoid":["soy"]})
        self.now = self.req(path,self.member)["meetAt"]
        self.assertFalse(self.req(path,self.member)["soloAvailable"])
        self.req("solo",self.member,{"group":gid,"avoid":[]},409)

    def test_host_updates_order_progress_and_members_see_it(self):
        invite = "https://app.grab.com/s/TestOnly"
        gid = self.req("groups",self.host,{"mode":"regular","grabInvite":invite,
            "pickup":"Public Library, Main Road, Example Town",
            "pickupMap":"https://waze.com/ul?ll=3.31709,101.53875",
            "options":[{"name":"Demo Kitchen"}]})["id"]
        path = "groups/"+gid
        self.req(path+"/join",self.member,{})
        self.assertEqual(self.req(path,self.member)["orderStep"],"waiting")
        self.req(path+"/arrival",self.host,{"arrived":True},409)
        self.req(path+"/link",self.host,{"closeJoining":True})
        self.assertEqual(self.req(path,self.member)["orderStep"],"ready")
        self.assertIsNone(self.req(path,self.other)["orderStep"])
        self.req(path+"/arrival",self.member,{"arrived":True},403)
        self.req(path+"/arrival",self.host,{"arrived":True})
        self.assertEqual(self.req(path,self.member)["orderStep"],"arrived")
        self.req(path+"/arrival",self.host,{"arrived":False})
        self.assertEqual(self.req(path,self.member)["orderStep"],"ready")
        self.req(path+"/arrival",self.host,{"arrived":True})
        self.req(path+"/finish",self.host,{})
        self.assertEqual(self.req(path,self.member)["orderStep"],"arrived")
        self.req(path+"/arrival",self.host,{"arrived":False},409)
