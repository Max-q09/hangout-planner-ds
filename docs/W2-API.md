# W1 integration guide

Base URL is http://127.0.0.1:8000. Use one engine across the team. The standalone W2 server returns fixed example recommendations with stub=true. Routing and itineraries require an installed W3 engine. The OpenAPI schema is at /openapi.json. Allowed browser origins default to localhost and 127.0.0.1 on port 5173 over HTTP. Override W2_ORIGINS with a comma-separated list if needed.

## Minimal example

Copy w2-client.mjs into the frontend source folder. Use one client per signed-in user. Keep tokens private and out of URLs. The session token alone identifies the actor. The server rejects senderId and userId supplied in request bodies.

```js
import { plannerApi, encodeSlots, slotTime } from "./w2-client.mjs";

const base = "http://127.0.0.1:8000";
const guest = plannerApi(base);
const map = await guest.map();
const home = map.nodes.find(n => n.kind === "home");
const account = await guest.signup("rvce_demo", home.id);
const api = plannerApi(base, account.token);
const group = await api.create("After class");
await api.send(group.id, "Where should we go?");
const poll = await api.start(group.id, "2027-01-02");
await api.respond(poll.id, {
  slots: encodeSlots([24,25,26,27,28,29,30,31,32,33,34,35]),
  activities: ["cafe", "food", "park"],
  budgetMax: 500
});
const status = await api.close(poll.id);
for (const [start, end] of status.commonSlots) console.log(slotTime(start), slotTime(end));
const {recommendations, diagnostics} = await api.results(poll.id);
if (diagnostics.stub) console.log(recommendations);
else if (recommendations.length) console.log(await api.itinerary(poll.id));
else console.log(diagnostics.reason, status.fallback);
```

The example is for a new one-member group. For a group of friends, call api.add(group.id, username) for each registered friend before starting. Each person submits from their own client. Check pendingIds before the creator closes. The included live test illustrates this with four independent accounts.

## Routes

Send JSON. Protected routes require `Authorization: Bearer <token>`. Public routes are health, map, spots, routes and signup. Errors use `{"error":{"code":"...","message":"..."}}`. Handle 401 for invalid tokens, 403 for access denial, 404 for missing records, 409 for state conflicts, 422 for invalid inputs and 503 for failed writes.

| Method and route | Body or query | Main response |
| --- | --- | --- |
| GET /health | — | status, engine, city, synthetic |
| GET /map | — | nodes, edges, spots, city, timeZone, synthetic |
| GET /spots | Optional tag=cafe | List of spot records |
| GET /routes | from=67&to=81 | minutes, costRs, path and optional modes |
| POST /users | username, homeNodeId | id, username, homeNodeId, token (201) |
| GET /users/me | — | Current user without token |
| POST /groups | name | New group including creator (201) |
| GET /groups | — | Current user's groups |
| GET /groups/{gid} | — | id, name, createdBy, memberIds, members, openPollId |
| POST /groups/{gid}/members | username | Updated group |
| DELETE /groups/{gid}/members/me | — | Empty success (204) |
| POST /groups/{gid}/messages | text | Message with server ID, senderId and UTC sentAt (201) |
| GET /groups/{gid}/messages | Optional before=messageId | messages in chronological order, nextBefore or null |
| POST /groups/{gid}/polls | `date` as YYYY-MM-DD, or `dates`: 1 to 7 candidate days | Open poll with `dates` (201) |
| GET /groups/{gid}/polls | — | Visible polls, newest first |
| GET /polls/{pid} | — | Poll status and the viewer's own response |
| POST /polls/{pid}/responses | slots, activities, budgetMax, optional homeNodeId, `days` (subset of the poll's dates, default all) and `durationSlots` (4 to 16 half-hours, default none) | Updated poll, overwrites own previous answer |
| POST /polls/{pid}/close | — | Creator only, requires all current members |
| GET /polls/{pid}/recommendations | — | pollId, commonSlots, fallback, recommendations, diagnostics |
| GET /polls/{pid}/itinerary | — | pollId, stops, optional window and warnings |
| PATCH /polls/{pid}/itinerary | ops array, editor only | Updated itinerary |

## Time and display rules

- The creator offers one or more candidate days (`dates`, at most seven). Each member ticks the days they can make (`days`) and marks free half-hours once, which apply to every day they ticked. On close, `date` becomes the first day everyone can make with a shared run long enough; with no such day it is the day the most members can make. Each member can also say how long they want to hang out (`durationSlots`, in half-hours). The group length is the shortest answer, reported as `durationSlots` on the poll. Shared runs must be at least that long (four half-hours if nobody answered), and W3 plans inside the first `durationSlots` half-hours of each run, while `commonSlots` still lists the whole runs. Slot 0 begins at midnight IST. A range [24,38) means 12:00 to 19:00 with 38 excluded. Slot boundary 48 means 24:00.
- Use encodeSlots on selected **indices**. It returns a safe JSON number. JS bitwise operations on ordinary numbers lose the upper bits. Use decodeSlots to restore the 48-cell grid.
- The six tags are cafe, movie, park, gaming, food and shopping. Pick at least one. A zero mask means unavailable. Zero rupees permits free spots. Budget is per person per spot, with fare shown separately.
- For chat, call `const stop = api.watchChat(gid, onPage, onError)` and return stop from the React effect. It fetches immediately and waits three seconds after each completed request. Merge messages by ID, preserve older pages and render text as text. Fetch older messages with api.messages(gid, nextBefore).
- Poll status includes answeredIds, pendingIds, createdBy, editorId, myResponse, status, commonSlots, fallback and timeZone. A new member joins the open poll. Leaving withdraws the open answer. If the poll creator leaves, control transfers. Closed votes stay frozen. Only current members who participated may see those results.
- Common windows need four consecutive half-hours. Without one, fallback gives startSlot, endSlot and availableCount for the earliest best half-hour, or null if nobody is free. No recommendations are generated from a partial slot.
- Each recommendation has rank, spotId, spot, score and perUser keyed by user ID. Connect each path's **node IDs** on the map. Spot IDs belong to a separate namespace. Each path includes the source and destination. Results can contain fewer than three entries when filters are tight.
- The itinerary begins at W3's highest-ranked suggestion. Each stop provides spotId, startSlot and endSlot. Show W3 warnings if present. Use the actual stop IDs for edits. Move to the end by setting beforeSpotId to null. A batch succeeds together or rolls back.
- Example edit payload is `{"ops":[{"op":"move","spotId":34,"beforeSpotId":null}]}`. Removal uses `{"ops":[{"op":"remove","spotId":33}]}`. The final stop cannot be removed. The other W3 format `{"op":"move_before","spotId":34,"before":null}` also works.
