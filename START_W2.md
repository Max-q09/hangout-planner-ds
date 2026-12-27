# Bengaluru Hangout Planner · W2 only

Run the combined API from the repository root with the commands below. The default engine uses planner/ and data/city.json. The W2 package also runs independently with a fixed recommendation stub.

## Four-week checklist against the artifact

| Week | W2 work checked | Where to inspect |
| --- | --- | --- |
| 1 | Custom HashMap, separate chaining, resize above 0.75, HashSet, intersections and 48 half-hour bits | structures/hash_map.py, structures/bitmask.py and tests/test_w2_structures.py |
| 2 | Username signup, group creation, member addition and leaving, membership checks, doubly linked chat history with 30-message pages | w2/api.py, w2/repository.py, w2/chat_history.py and structures/linked_list.py |
| 2 | 12 users, three groups and sample chats | w2/seed.py |
| 3 | One active poll per group, submit or replace each vote, track answered and pending users, creator-only close | w2/api.py, w2/models.py and w2/repository.py |
| 3 | Bitwise AND, every continuous window of two hours or longer, earliest best-attended half-hour if needed | w2/availability.py and Slots.free_runs in structures/bitmask.py |
| 3 | Fixed recommend(responses, commonSlots, k=3) for independent development | w2/stub.py |
| Later | Messaging features: live updates, direct chats, replies, reactions, receipts, photos, search and invites | w2/chat_api.py, w2/messaging.py, w2/realtime.py, w2/media.py and tests/test_w2_chat.py |
| 4 | Pass closed poll responses and common windows to either supplied W3 engine | w2/engines.py and test_recommend_contract |
| 4 | JSON startup and shutdown, save on every successful write and recover from failed writes | w2/repository.py and w2/api.py |

The W2 [API reference](docs/W2-API.md) lists all routes, request fields and error codes. The [walkthrough](docs/W2-WALKTHROUGH.md) covers the worked four-person example, and the [data structures guide](docs/DATA-STRUCTURES.md) covers all five structures.

## Start on Windows

1. Open the project folder. Use Python 3.11 or later. The reference tests used Python 3.12 on Linux. The Windows launcher itself has not been run on Windows.
2. Double-click **RUN_W2.cmd**. The first dependency installation requires internet access.
3. Choose **1** for a temporary four-person demo or **4** for W2 tests.
4. For a persistent sample, choose **3** before starting the server. Save the password it prints. All 12 sample users share it. The seed command will not overwrite an existing state file.
5. Choose **2** for the API and open [the interactive docs](http://127.0.0.1:8000/docs). Paste a seed token into Authorize, or create a user with a password and a home ID from GET /map. Paste the returned token alone.

## Terminal alternative

In the extracted folder, create a virtual environment with `python -m venv .venv`. Activate it, then run the following commands.

```sh
python -m pip install -r requirements-w2.txt
python -m pytest -q tests/test_w2_api.py tests/test_w2_chat.py tests/test_w2_structures.py
python -m w2.demo
python -m uvicorn w2.api:app --workers 1 --timeout-graceful-shutdown 2
```

Run `python -m w2.live_check` separately for an optional local JavaScript check with Node 18 or newer.

## What the demonstration means

- **Standalone** uses the week-three stub. The account, group, chat, poll, bitmask, budget checks and persistence are real. The three Bengaluru places, travel times and example paths are fixtures. No W3 route or itinerary is computed. Those endpoints report 501 in this mode after access checks.
- **Inside either supplied repo** the 60-spot planner is selected automatically. Menu option 5 selects stub, planner or alternate. In PowerShell use `$env:W3_ENGINE="alternate"` to choose the 120-spot implementation. The real demo checks routes and itinerary edits after restart. All maps are synthetic.
- **Storage** uses a separate file in w2/local for each mode. Set W2_STATE to select another path. Run one process per file. People sign in with a username and password, and bearer tokens identify requests. A forgotten password cannot be reset. For public hosting, see docs/HOSTING.md.
- **No shared time** returns an attendance suggestion, never a fabricated group window. If nobody is free, the suggestion is null. Prices are venue costs per person. Fares appear separately.

## Saved data after a map change

The app records a map ID in each snapshot so a regenerated city cannot silently change stored homes or stops. If the JSON file is from an earlier build without a map ID, or uses another map, the app stops before writing. Keep the original file and use a fresh path. For PowerShell, set `$env:W2_STATE="w2/local/new-demo.json"` before seeding or starting the API. Keep local snapshots out of Git. An HTTP 409 with code `state_changed` means another writer changed the file. Stop other writers and restart the API.

The W2 tests exercise all available engines. To check the root suite, run `python -m pytest -q`. The separate alternate W3 tests run from backend with `python -m pytest -q tests`.
