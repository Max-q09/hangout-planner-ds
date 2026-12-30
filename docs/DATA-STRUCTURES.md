# Data structures guide

The app is a group messenger where friends plan hangouts. Five data structures, written from scratch, sit behind it. They live in [`structures/`](../structures), one file each, and import nothing from the app.

| # | File | Classes | Main jobs in the app |
| --- | --- | --- | --- |
| 1 | [`hash_map.py`](../structures/hash_map.py) | `HashMap`, `HashSet` | Users, usernames, password hashes, sign-in tokens, chats, invites, members, reactions, votes, receipts, live connections |
| 2 | [`bitmask.py`](../structures/bitmask.py) | `Slots` | Each person's free time, and the time everyone shares |
| 3 | [`graph.py`](../structures/graph.py) | `Graph`, `Arc` | The city: homes, places, roads, buses and metro |
| 4 | [`min_heap.py`](../structures/min_heap.py) | `MinHeap`, `TopK` | Shortest routes, the best three places, counting plan votes, newest search results |
| 5 | [`linked_list.py`](../structures/linked_list.py) | `DoublyLinkedList` | Chat messages, and the stops of a plan |

Python lists are the only library container inside these files, and they are used as plain arrays. [`tests/test_structures_are_ours.py`](../tests/test_structures_are_ours.py) fails if one of the files uses `dict`, `set`, `deque` or `heapq`.

## 1. Hash map and hash set

An array of buckets, where each bucket is the head of a singly linked chain. `put` hashes the key, picks a bucket and walks its chain. When the table would pass 75% full, the array doubles and every entry moves to its new bucket.

| Operation | Average | Worst case |
| --- | --- | --- |
| `get`, `put`, `remove`, `contains` | O(1) | O(n), if every key lands in one bucket |
| Resize | O(n), which averages out to O(1) per insert | O(n) |
| `HashSet.intersection` | O(smaller set) | O(a × b) |

**Where the app uses it**

| Feature | What is stored | File |
| --- | --- | --- |
| Knowing who sent a request | token → user | `w2/repository.py` |
| Refusing a taken username, and finding the account at sign-in | username → user | `w2/repository.py` |
| Invites waiting for an answer | invite ID → invite, user or group ID → set of invite IDs | `w2/asks.py` |
| Votes between plans | user ID → plan, plan → count | `w2/voting.py` |
| Checking a password, and pausing after wrong guesses | user ID → password hash, user ID → wrong guesses | `w2/api.py`, `w2/passwords.py` |
| Opening a chat | chat ID → chat | `w2/repository.py` |
| Showing your chat list | user ID → set of chat IDs, so other chats are never scanned | `w2/messaging.py` |
| Groups in common | intersection of two people's chat sets | `w2/messaging.py`, `common_groups` |
| Reactions, votes and stars | user ID → emoji or choices, so a second tap replaces the first | `w2/models.py`, `w2/messaging.py` |
| Jumping to a quoted message | message ID → its linked list node | `w2/chat_history.py` |
| Sending live updates | user ID → open connections | `w2/realtime.py` |

## 2. Bitmask

A day has 48 half-hours, so one person's free time fits in a 48-bit integer. Bit `i` is the half-hour that starts at `i × 30` minutes.

```text
slot        22 23 24 25 26 27 28 29
sai          1  1  1  1  1  1  0  0
diya         0  1  1  1  1  1  1  1
aditya       0  0  1  1  1  1  1  0
AND          0  0  1  1  1  1  0  0     everyone is free from slot 24 to 28, 12:00 to 14:00
```

| Operation | Time |
| --- | --- |
| Combine one more person (`and_`) | O(1) |
| Check someone is free for a whole window (`covers`) | O(1) |
| Find the shared windows (`free_runs`) | O(48), one scan |
| Whole poll with n people | O(n) per day offered |

**Where the app uses it:** `w2/availability.py`, when a hangout poll closes. `good_times` slides a window mask across each day, and `covers` says who is free for all of it. If no plan suits everyone, this finds the largest majority without trying every combination of people. Several separate windows survive an AND. Comparing only start and end times would miss them.

## 3. Graph

Each node keeps a list of arcs: neighbour, minutes, rupees and travel mode. The city has 150 nodes and 301 edges. A 150 × 150 matrix would hold 22,500 cells for those 301 edges, so adjacency lists are the better fit.

| Operation | Time |
| --- | --- |
| `add_node` | O(1) |
| `add_edge` | O(degree), because it rejects duplicates |
| `neighbours` | O(degree) |
| Space | O(N + E) |

**Where the app uses it:** `planner/routing.py` runs Dijkstra from each friend's home. One run gives the travel time to every place, so ranking 60 places for four friends needs four runs, not 240.

## 4. Min-heap and TopK

A binary heap in an array. The children of index `i` are at `2i + 1` and `2i + 2`, and no child is smaller than its parent.

| Operation | Time |
| --- | --- |
| `push`, `pop` | O(log n) |
| `peek` | O(1) |
| `heapify` | O(n) |
| `TopK.offer` | O(log k), so the best k of n items cost O(n log k) |

`TopK` keeps the best k items in a min-heap. The root is the weakest one kept, so a new item only has to beat the root.

**Where the app uses it**

- `planner/routing.py`: Dijkstra's frontier. The next node to settle is always the root.
- `planner/recommend.py`: the three best places out of all that fit.
- `w2/availability.py`, `good_times`: the groups a plan could suit, largest first, to find times with a place that fits.
- `w2/voting.py`, `leaders`: the plan with the most votes, and any that tie with it.
- `w2/messaging.py`, `search`: the newest matches across all your chats, without sorting every match.

## 5. Doubly linked list

Each node points both ways, with a sentinel node at each end, so inserting and removing never need a special case for an empty list.

| Operation | Time |
| --- | --- |
| `append`, `prepend`, `insert_before`, `remove` | O(1), given the node |
| `move_before` | O(1), because it relinks and copies nothing |
| `find` | O(n) |

**Where the app uses it**

- **Chat history** (`w2/chat_history.py`). A new message is appended at the tail. Scrolling up asks for the 30 messages before the oldest one on screen: the hash map finds that node in O(1), then the list walks backwards 30 steps. The cost is the same for a chat of 100 messages or 100,000.
- **The plan's stops** (`planner/itinerary.py`). Dragging a stop is one `move_before`. Recalculating the times afterwards takes one pass over the stops.

## Following one hangout through all five

1. A message arrives. Its token is looked up in a **hash map**, and the message is appended to the chat's **linked list**.
2. Someone taps **Plan**. Each answer stores a **bitmask** of free half-hours in a **hash map** keyed by person, so changing an answer replaces the old one.
3. The poll closes. ANDing the **bitmasks** gives the shared window. If nothing suits everyone, a **min-heap** hands over smaller groups, largest first, down to a bare majority.
4. Dijkstra runs over the city **graph** from each home, using the **min-heap** as its frontier.
5. **TopK** keeps the three best places.
6. The stops go into another **linked list**, which friends can reorder by dragging.
7. Up to three plans are posted. Votes are counted in a **hash map** and ranked by a **min-heap**, and the winner becomes the plan.
8. The plan is posted in the chat, and the **hash map** of open connections says which phones to update.

## Likely questions

**Why chaining and not open addressing?** Removal is simple. Members leave groups and reactions are taken back often. Open addressing would need tombstones for that.

**Why pair the linked list with a hash map?** Finding a message in a linked list is O(n). The hash map gives the node directly, and the list keeps the order. Neither does both jobs alone.

**Why not an array for chat?** An array would also work for appending. The list gives an O(1) removal and a stable node to page from. The same structure also handles reordering stops, where an array would shift items.

**Is anything O(n) per message?** Yes. Each change saves the whole app to one JSON file, which is O(total data). That is a deliberate choice for a small local demo.

**Are there Python dicts elsewhere?** Yes. JSON replies are built as dicts, and `planner/` uses some dicts and sets as temporary working data, for example in `recommend.py`. The five structures themselves use none. `backend/w3/` is an alternate engine with its own copies and is not used by default.

## Tests

```sh
python -m pytest -q tests/test_structures_are_ours.py tests/test_w2_structures.py tests/test_graph_and_city.py tests/test_min_heap.py
```

These cover each structure on its own, including resizing, collisions, empty lists and heap order after random operations.
