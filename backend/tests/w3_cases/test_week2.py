import unittest
from math import inf
from fastapi import FastAPI
from fastapi.testclient import TestClient
from w3.graph import Graph, network, shortest_path, CITY
from api.w3_routes import router


class Week2(unittest.TestCase):
    def test_directed_dijkstra(self):
        g=Graph(5)
        g.add_edge(0,1,10)
        g.add_edge(0,2,2,2)
        g.add_edge(2,1,1,3)
        g.add_edge(1,3,2,8)
        g.add_edge(0,3,5,15)
        t=g.dijkstra(0)
        self.assertEqual(t.path(3),[0,2,1,3])
        self.assertEqual(t.costs[3],13)
        self.assertEqual(t.minutes,[0,3,2,5,inf])
        self.assertEqual(t.path(4),[])
        self.assertEqual(g.dijkstra(1).path(0),[])

    def test_weights_and_indices(self):
        g=Graph(2)
        for a,b,m,c in [(0,1,-1,3),(1,0,2,-2),(-1,0,1,1),(0,2,1,1)]:
            with self.assertRaises(ValueError):
                g.add_edge(a,b,m,c)
        self.assertEqual(shortest_path(0,0),(0,0,[0]))

    def test_w2_adapter(self):
        class Index:
            def __init__(self):self.data=[]
            def put(self,i,v): self.data.append(v)
            def get(self,i):return self.data[i]
        g=Graph(3,Index())
        g.add_edge(0,1,1,both=True)
        self.assertEqual(g.dijkstra(1).path(0),[1,0])

    def test_all_pairs_oracle(self):
        # Independent Floyd-Warshall comparison, including fare as a tie-breaker.
        g=network
        n=len(g.rows)
        mat=[[(inf,inf)]*n for _ in range(n)]
        for i in range(n):
            mat[i][i]=(0,0)
            for e in g.neighbours(i):
                mat[i][e.to]=min(mat[i][e.to],(e.minutes,e.costRs))
        for k in range(n):
            for i in range(n):
                a,b=mat[i][k]
                if a==inf:continue
                for j,(c,d) in enumerate(mat[k]):
                    if (a+c,b+d)<mat[i][j]:
                        mat[i][j]=(a+c,b+d)
        for i in range(n):
            t=g.dijkstra(i)
            self.assertEqual(list(zip(t.minutes,t.costs)),mat[i])
            self.assertNotIn(inf,t.minutes)
            for j in range(n):
                path=t.path(j)
                self.assertEqual((path[0],path[-1]),(i,j))
                self.assertLessEqual(len(path),n)
                total=[0,0]
                for a,b in zip(path,path[1:]):
                    e=next(e for e in g.neighbours(a) if e.to==b)
                    total[0]+=e.minutes
                    total[1]+=e.costRs
                self.assertEqual(tuple(total),mat[i][j])



    def test_map_and_route_contracts(self):
        app=FastAPI()
        app.include_router(router)
        client=TestClient(app)
        self.assertEqual(client.get('/map').json(),CITY)
        r=client.get('/routes?from=60&to=74')
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json(),dict(minutes=14,costRs=21,path=list(range(60,75,2))))
        for url in ('/routes?from=-1&to=7','/routes?from=2&to=150','/routes?from=1'):
            self.assertEqual(client.get(url).status_code,422)
