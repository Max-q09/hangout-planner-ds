import unittest
from time import perf_counter
from unittest.mock import patch
from w3.graph import CITY, network, shortest_path
from w3.recommendation import recommend, windows


def group(homes=(15,27,106,144), budget=700, tags=('cafe','park','gaming','food','shopping','movie')):
    return {str(i): dict(homeNodeId=h, budgetMax=budget, activities=list(tags), slots=(1<<48)-1)
            for i,h in enumerate(homes)}


class Week3(unittest.TestCase):
    def test_everyone_free_and_one_dijkstra_per_member(self):
        people = group()
        with patch.object(network,'dijkstra',wraps=network.dijkstra) as spy:
            start = perf_counter()
            top = recommend(people,[(24,36)])
            self.assertLess(perf_counter()-start,2)
            self.assertEqual(spy.call_count,4)
        self.assertEqual(len(top),3)
        self.assertEqual(len(top[0]['perUser']),4)
        for r in top:
            dest = CITY['spots'][r['spotId']]['nodeId']
            for uid,trip in r['perUser'].items():
                self.assertEqual(shortest_path(people[uid]['homeNodeId'],dest),
                                 (trip['minutes'],trip['costRs'],trip['path']))

    def test_nobody_in_budget(self):
        self.assertEqual(recommend(group(budget=50,tags=['movie']),[(24,36)]),[])

    def test_one_member_far_away_and_exact_score(self):
        people = group((1,15,33,149))
        people['0']['activities']=['cafe']
        people['1']['activities']=['gaming','cafe']
        people['2']['budgetMax']=400
        trees=[network.dijkstra(r['homeNodeId']) for r in people.values()]
        expected=[]
        for s in CITY['spots']:
            if s['priceLevel']>400 or s['opensAt']>24 or s['closesAt']<36:
                continue
            times=[t.minutes[s['nodeId']] for t in trees]
            share=sum(s['tags'][0] in r['activities'] for r in people.values())/4
            gap=max(times)-min(times)
            value=3*share + (1-s['priceLevel']/400) - 2*(max(times)/60) - gap/60
            expected.append((-value,max(times),gap,s['id']))
        actual=recommend(people,[(24,36)])
        self.assertEqual([r['spotId'] for r in actual],[r[3] for r in sorted(expected)[:3]])
        for r, item in zip(actual,sorted(expected)):
            self.assertAlmostEqual(r['score'],-item[0])
            self.assertEqual(r['perUser']['3']['path'][0],149)
            self.assertLessEqual(CITY['spots'][r['spotId']]['priceLevel'],400)

    def test_closed_or_unmatched(self):
        self.assertEqual(recommend(group(),[(0,4)]),[])
        self.assertEqual(recommend(group(),[]),[])
        self.assertEqual(recommend(group(tags=()),[(24,36)]),[])
        self.assertEqual(recommend({},[(24,36)]),[])
        self.assertEqual(recommend(group(tags=['park']),[(32,42)]),[])

    def test_multiple_windows_and_midnight_mask(self):
        self.assertEqual(windows(15<<44),[(44,48)])
        self.assertEqual(windows(0),[])
        self.assertEqual(recommend(group(),[(0,5),(24,36)]),
                         recommend(group(),((1<<12)-1)<<24))
        with self.assertRaises(ValueError):
            windows([(5,49)])

    def test_free_entry(self):
        top=recommend(group(budget=0),[(24,36)],k=60)
        self.assertTrue(top)
        self.assertTrue(all(CITY['spots'][r['spotId']]['priceLevel']==0 for r in top))
        self.assertEqual(recommend(group(),[(24,36)],k=0),[])
