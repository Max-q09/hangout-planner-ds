import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.w3_routes import router, itineraries
from w3 import StopList, build_itinerary, recommend, shortest_path
from w3.graph import CITY


class Week4(unittest.TestCase):
    def test_double_links(self):
        s=StopList([2,3])
        s.insert_after(None,1)
        s.move_before(3,1)
        s.move_before(1)
        self.assertEqual(list(s),[3,2,1])
        n=s.root.prev
        for v in [1,2,3]:
            self.assertEqual(n.value,v)
            n=n.prev
        self.assertIs(n,s.root)
        for v in [2,3,1]:
            s.remove(v)
        self.assertIs(s.root.prev,s.root)
        self.assertIs(s.root.next,s.root)

    def test_invalid_move_atomic(self):
        s=StopList([1,2])
        with self.assertRaises(ValueError):
            s.move_before(1,9)
        self.assertEqual(list(s),[1,2])
        with self.assertRaises(ValueError):
            s.insert_after(2,1)

    def test_greedy_different_activities(self):
        ids=[0,6,1,2,3,4,5]
        plan=build_itinerary(ids,[(24,36)],[1,15])
        stops=plan['stops']
        self.assertEqual(len(stops),4)
        self.assertEqual(stops[0]['spotId'],0)
        self.assertNotIn(6,[s['spotId'] for s in stops])
        seen=[]
        for j, stop in enumerate(stops):
            spot=CITY['spots'][stop['spotId']]
            self.assertNotIn(spot['tags'][0],seen)
            self.assertTrue(spot['opensAt']<=stop['startSlot']<stop['endSlot']<=spot['closesAt'])
            self.assertLessEqual(stop['endSlot'],36)
            if j:
                prev=stops[j-1]
                node=CITY['spots'][prev['spotId']]['nodeId']
                time=shortest_path(node,spot['nodeId'])[0]
                feasible=[shortest_path(node,CITY['spots'][i]['nodeId'])[0] for i in ids
                          if CITY['spots'][i]['tags'][0] not in seen]
                self.assertEqual(time,min(feasible))
                self.assertGreaterEqual(30*(stop['startSlot']-prev['endSlot']),time)
            seen.extend(spot['tags'])

    def test_no_invented_stops(self):
        self.assertEqual(build_itinerary([],[(24,36)],[])['stops'],[])
        self.assertEqual(build_itinerary([0,1],[],[])['stops'],[])
        self.assertEqual(build_itinerary([0,1],[(1,6)],[])['stops'],[])
        self.assertEqual(len(build_itinerary([0,6,12],[(24,36)],[1])['stops']),1)
        self.assertEqual(len(build_itinerary([0,1],[(24,25)],[1])['stops']),1)
        with self.assertRaises(ValueError):
            build_itinerary([-1],[(24,36)],[1])

    def test_integration_and_refresh(self):
        app=FastAPI()
        app.include_router(router)
        client=TestClient(app)
        url='/polls/p1/itinerary'
        self.assertEqual(client.get('/polls/missing/itinerary').status_code,404)
        homes=[15,27,106,144]
        activities=['cafe','food','gaming','shopping','movie','park']
        responses={str(h):dict(homeNodeId=h,activities=activities,budgetMax=700,
                                slots=((1<<12)-1)<<24) for h in homes}
        ranked=recommend(responses,[(24,36)])
        plan=itineraries.create('p1',[r['spotId'] for r in ranked],[(24,36)],homes)
        self.assertEqual(client.get(url).json(),plan)
        self.assertTrue(2<=len(plan['stops'])<=4)
        self.assertEqual(plan['stops'][0]['spotId'],ranked[0]['spotId'])
        a,b=[v['spotId'] for v in plan['stops'][:2]]
        response=client.patch(url,json=dict(op='move_before',spotId=b,before=a))
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['stops'][0]['spotId'],b)
        self.assertEqual(TestClient(app).get(url).json(),response.json())
        bad=client.patch(url,json=dict(op='remove',spotId=200))
        self.assertEqual(bad.status_code,422)
        self.assertEqual(client.get(url).json(),response.json())
        shortened=client.patch(url,json=dict(op='remove',spotId=a))
        self.assertEqual(len(shortened.json()['stops']),len(plan['stops'])-1)
        self.assertEqual(client.get(url).json(),shortened.json())
