# Explaining W2 in the lab

## A short introduction

“My part starts when friends sign up and ends when the planner receives their shared free time. I built the hash map and set for people and votes, a doubly linked list for chat, and a 48-bit integer for each person's availability. My FastAPI layer checks membership and calls our teammates’ routing and ranking engine. If the group cannot meet for two hours, I show the strongest partial option so they can reconsider.”

## Trace a real call

1. In w2/api.py, POST /polls/{pid}/responses identifies the caller from the bearer token. It checks the poll and current group membership.
2. In w2/models.py, Answer checks the 48-bit limit, whole-rupee budget and selected tags. The repository uses the sign-up home unless this answer supplies another valid home.
3. In w2/repository.py, respond replaces the value at the person's ID. A second click updates one vote. It cannot increase the number of voters.
4. The creator closes the poll once everyone has answered, or plans without the people who haven't. In w2/availability.py, availability intersects their masks. free_runs extracts maximal runs at least four slots long. If no plan suits everyone, good_times finds the largest majority that one does suit, and the plan names who it leaves out. The organiser can reopen the poll so people can change their answers.
5. In w2/engines.py, prepare calls the selected W3 implementation. The default uses the W2Backend protocol, plus W2's HashMap for graph adjacency and itinerary records. The alternate uses its own graph and receives a W2 map for responses and itinerary records. When the planner package is absent, w2/stub.py supplies the fixed week-three recommendations independently.
6. The transaction writes the new state once. A later read returns the edited list. The application does not rebuild it just because the user refreshed.

## Why these structures work

| Core operation | Implementation | Time before persistence |
| --- | --- | --- |
| Find a username or poll | Hash key, choose an array bucket, follow its chain | Expected O(1), worst O(n) |
| Add an entry | Update an existing key or prepend a chain node. Double capacity before crossing 0.75 load | Expected amortized O(1), O(n) resize |
| Intersect two sets | Probe the larger map for keys in the smaller one | Expected O(min(a,b)) for comparably loaded tables |
| Add a chat message | Link the old tail and new node in both directions, then index the ID | Expected amortized O(1) |
| Read a page | Find the cursor by ID, follow prev up to 30 times and reverse that page | Expected O(page size) |
| Find full overlap | AND n fixed-width masks and scan one day | O(n + 48) |
| Find partial attendance | Count members in each half hour, choosing the earliest maximum | O(48n) with 48 counters |
| Save the project | Serialize all users, groups, messages, votes and itineraries | O(total saved data) plus sorting member IDs |

Python's hash function supplies a hash value. The buckets, chaining, lookup, removal and rehashing are implemented in structures/hash_map.py. Mapping exposes the read interface that W3 expects. HashSet uses the same table with a marker value. JSON response objects and serialization use ordinary Python records. No dict, set or deque backs the core structures. The separate W3 implementations retain their original use of Python collections for some metadata and intermediate calculations. The W2 checks do not certify a blanket ban across the teammates' code.

## Work the example by hand

| Person | Free interval in IST | Slot run | Budget |
| --- | --- | --- | --- |
| Sai | 11 am to 7 pm | [22,38) | ₹500 |
| Diya | 11:30 am to 7:30 pm | [23,39) | ₹600 |
| Aditya | Noon to 8 pm | [24,40) | ₹550 |
| Sana | 11 am to 7:30 pm | [22,39) | ₹650 |

The latest start is slot 24 and the earliest end is 38. All 14 half-hours survive the AND. The common period lasts seven hours. Using a mask also handles several disjoint windows. A simple maximum of start times would miss that case.

A half-hour shared by everyone can still fall short of the two-hour requirement. If no majority can meet for two hours either, the fallback reports attendance without creating an itinerary. If all masks are zero, the API returns no fallback. The organiser can reopen the poll, or start another.

## Decisions to defend

- **Member identity.** A username is easy to guess, so signing in also needs the password. Signup and sign-in return a random token, and requests are identified by that token, never by a self-declared sender. Only a salted scrypt hash of the password and a SHA-256 hash of the token are saved. Ten wrong passwords in a row pause that account's sign-in for a minute. There is no email address, so a forgotten password cannot be reset.
- **Member changes.** Freezing a poll before everyone responds could drop a member's budget. Closing waits for current members unless the creator chooses to plan without them, and the plan then names who was skipped. Open polls track joins and leaves. Closed participant records remain fixed. Only current members who participated can view the routes. The creator controls edits. If they leave, the earliest remaining participant by user ID takes over.
- **Ranking.** The W3 weighted score considers the longest travel time, the highest fare and the gap between people for both. It can choose a longer trip when other factors compensate. The lowest budget is a hard filter on each individual venue. Travel and total spending over multiple stops are separate concerns.
- **Integration.** A map ID is meaningful only in its own file. W2 selects one whole W3 implementation per process. It never combines a route from one with the venues of the other.
- **Durability.** A single lock serializes mutations, including simultaneous close requests. State is flushed to a temporary file in the destination directory before replacement. If validation, W3 editing or writing fails, the previous snapshot restores both teams' state. This design trades write speed for a simple local demo. Concurrent server processes and large public workloads would require a different storage design.

## Review and verification

The initial check found two W3 contracts, incompatible node IDs and a pre-existing one-newline discrepancy in the alternate generated SVG. The adapters isolate those contracts. During testing, an invalid second delete in an edit batch returned a last-stop conflict instead of an unknown-stop error. The adapter now checks the ID first and the test verifies that the original plan survives. Additional tests cover failure during file replacement, simultaneous poll creation and closing, membership changes, duplicate votes, cross-group cursors, a high-bit evening slot and recovery after restart.

The final package was tested with Python 3.12 and Node 24 on Linux. See START_W2.md for separate standalone and integration results.

## Design references

| Source | How it informed W2 |
| --- | --- |
| [Open Data Structures on chaining](https://opendatastructures.org/ods-python/5_1_ChainedHashTable_Hashin.html) | Collision chains and resizing. The 0.75 threshold comes from the project. |
| [Open Data Structures on linked lists](https://opendatastructures.org/ods-python/3_2_DLList_Doubly_Linked_Li.html) | Forward and reverse links for chat. |
| [MDN on bitwise AND](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Operators/Bitwise_AND) | BigInt in the JS helper avoids losing evening slots. |
| [Pydantic strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/) | Reject booleans and strings for masks and budgets. |
| [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/lifespan/) | Load data at startup and save on normal shutdown. |
| [FastAPI process memory](https://fastapi.tiangolo.com/deployment/concepts/) | One process per JSON state file. |
| [FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/) | Explicit origins for Vite and authorization headers. |
| [FastAPI bearer tokens](https://fastapi.tiangolo.com/tutorial/security/first-steps/) and [Python secrets](https://docs.python.org/3/library/secrets.html) | Token transport and random token generation. |
| [Python RLock](https://docs.python.org/3/library/threading.html#rlock-objects) | W3's save hook can re-enter the repository on the same thread. |
| [Python JSON](https://docs.python.org/3/library/json.html) and [os.replace](https://docs.python.org/3/library/os.html#os.replace) | Store ordered records and replace a complete file. |
| [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/) and [pytest temporary paths](https://docs.pytest.org/en/stable/how-to/tmp_path.html) | Exercise the HTTP contract against isolated files. |
