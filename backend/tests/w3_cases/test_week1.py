import json
import random
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from generate_w3_city import generate, TAGS, svg
from w3.heap import MinHeap


class Week1(unittest.TestCase):
    def test_random_mixed_operations(self):
        rng = random.Random(42)
        q, items = MinHeap(), []
        for _ in range(1500):
            if not items or rng.random() < .6:
                value = rng.randrange(-80,80)
                q.push(value)
                items.append(value)
            else:
                expected = min(items)
                self.assertEqual(q.peek(),expected)
                self.assertEqual(q.pop(),expected)
                items.remove(expected)
        self.assertEqual([q.pop() for _ in range(len(q))],sorted(items))
        for op in (q.peek,q.pop):
            with self.assertRaises(IndexError):
                op()

    def test_reproducible_city(self):
        city=generate()
        root=Path(__file__).resolve().parents[2]
        self.assertEqual(city,json.loads((root/'w3/city.json').read_text()))
        self.assertEqual(svg(city),(root/'city.svg').read_text(encoding='utf8'))
        ET.fromstring(svg(city))
        self.assertEqual([len(city[k]) for k in ('nodes','edges','spots')],[150,300,120])
        self.assertEqual(sum(n['kind']=='home' for n in city['nodes']),30)
        self.assertEqual(sum(e['mode']=='metro' for e in city['edges']),7)
        for tag in TAGS:
            self.assertEqual(sum(tag in s['tags'] for s in city['spots']),20)
        for s in city['spots']:
            self.assertEqual(city['nodes'][s['nodeId']]['kind'],'spot')
            self.assertTrue(0<=s['opensAt']<s['closesAt']<=48)
            self.assertGreaterEqual(s['priceLevel'],0)

    def test_complete_addresses(self):
        c=generate()
        self.assertEqual(len({s['nodeId'] for s in c['spots']}),120)
        self.assertEqual(len({s['name'] for s in c['spots']}),120)
        self.assertEqual(len({n['address'] for n in c['nodes']}),150)
        colonies={n['colony'] for n in c['nodes']}
        self.assertEqual(len(colonies),30)
        for name in colonies:
            self.assertEqual(sum(n['colony']==name and n['kind']=='home' for n in c['nodes']),1)
            self.assertEqual(sum(s['colony']==name for s in c['spots']),4)
        self.assertEqual(len({e['road'] for e in c['edges'] if e['mode']!='metro'}),43)
        for edge in c['edges']:
            for k in ('from','to'):
                self.assertIn(edge['road'],c['nodes'][edge[k]]['roads'])
