"""Undirected city loader and single-source Dijkstra using the W3 heap."""
import json
from pathlib import Path
from dataclasses import dataclass
from math import inf
from .heap import MinHeap


@dataclass(frozen=True)
class Edge:
    to: int
    minutes: int
    costRs: int
    mode: str


@dataclass
class Tree:
    minutes: list
    costs: list
    parents: list
    modes: list

    def path(self, dest):
        if type(dest) is not int or not 0 <= dest < len(self.minutes):
            raise ValueError("unknown destination")
        path = []
        if self.minutes[dest] != inf:
            while dest != -1:
                path.append(dest)
                dest = self.parents[dest]
        path.reverse()
        return path


class Graph:
    """Dense integer IDs. Optionally inject W2's get/put hash map for adjacency."""
    def __init__(self, n=0, index=None):
        self.index = index
        self.rows = []
        for _ in range(n):
            self.add_node()

    def add_node(self):
        i = len(self.rows)
        self.rows.append([] if self.index is None else None)
        if self.index is not None:
            self.index.put(i, [])
        return i

    def neighbours(self, i):
        if type(i) is not int or not 0 <= i < len(self.rows):
            raise ValueError("unknown node")
        return self.rows[i] if self.index is None else self.index.get(i)

    def add_edge(self, a, b, minutes, costRs=0, mode="walk", both=False):
        if any(type(v) is not int or v < 0 for v in (minutes, costRs)):
            raise ValueError("weights must be non-negative integers")
        left, right = self.neighbours(a), self.neighbours(b)
        left.append(Edge(b, minutes, costRs, mode))
        if both:
            right.append(Edge(a, minutes, costRs, mode))

    def dijkstra(self, source):
        self.neighbours(source)
        n = len(self.rows)
        tree = Tree([inf]*n, [inf]*n, [-1]*n, [None]*n)
        tree.minutes[source] = tree.costs[source] = 0
        queue = MinHeap()
        queue.push((0, 0, source))
        while queue:
            time, fare, u = queue.pop()
            if (time, fare) != (tree.minutes[u], tree.costs[u]):
                continue  # a faster route was discovered after this entry was queued
            for edge in self.neighbours(u):
                v = edge.to
                key = time + edge.minutes, fare + edge.costRs
                if key < (tree.minutes[v], tree.costs[v]):
                    tree.minutes[v], tree.costs[v] = key
                    tree.parents[v], tree.modes[v] = u, edge.mode
                    queue.push((*key, v))
        return tree



CITY = json.loads(Path(__file__).with_name('city.json').read_text(encoding='utf8'))


def make_graph(index=None):
    """Supply a fresh W2 HashMap when available. Each JSON edge is two-way."""
    network = Graph(len(CITY['nodes']), index)
    for edge in CITY['edges']:
        network.add_edge(edge['from'], edge['to'], edge['minutes'],
                         edge['costRs'], edge['mode'], both=True)
    return network


network = make_graph()


def shortest_path(fromNode, toNode):
    """Return minutes, rupees and node IDs. Break equal-time ties by fare."""
    tree = network.dijkstra(fromNode)
    path = tree.path(toNode)
    if not path:
        raise ValueError('no route between nodes')
    return tree.minutes[toNode], tree.costs[toNode], path
