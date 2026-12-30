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
const account = await guest.signup("rvce_demo", "a long password", home.id);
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

The example is for a new one-member group. With a single plan the poll is final at once. With several, api.votePlan(poll.id, 0) votes for the first. For a group of friends, call api.ask(username, group.id) for each registered friend, who accepts with api.acceptAsk(id), before starting. Each person submits from their own client. Check pendingIds before the creator closes. The included live test illustrates this with four independent accounts.

## Routes

Send JSON. Protected routes require `Authorization: Bearer <token>`. Public routes are health, map, spots, routes, signup and sign-in. Errors use `{"error":{"code":"...","message":"..."}}`. Handle 401 for invalid tokens, 403 for access denial, 404 for missing records, 409 for state conflicts, 422 for invalid inputs and 503 for failed writes.

| Method and route | Body or query | Main response |
| --- | --- | --- |
| GET /health | — | status, engine, city, synthetic |
| GET /map | — | nodes, edges, spots, city, timeZone, synthetic |
| GET /spots | Optional tag=cafe | List of spot records |
| GET /routes | from=67&to=81 | minutes, costRs, path and optional modes |
| POST /users | username, password (8 to 128 characters), homeNodeId | id, username, homeNodeId, token (201). 409 duplicate_username if taken, ignoring capitals |
| POST /sessions | username, password | The same as signup, with a new token (201). 401 wrong_login, or 429 too_many_tries after 10 wrong passwords in a row |
| DELETE /sessions | — | Signs out this token only (204) |
| GET /users/me | — | Current user without token |
| POST /groups | name | New group including creator (201) |
| GET /groups | — | Current user's groups |
| GET /groups/{gid} | — | id, name, createdBy, memberIds, members, openPollId |
| DELETE /groups/{gid}/members/me | — | Empty success (204) |
| POST /groups/{gid}/messages | See [Messages](#messages) | Message with server ID, senderId and UTC sentAt (201) |
| GET /groups/{gid}/messages | Optional before=messageId | messages in chronological order, nextBefore or null |
| POST /groups/{gid}/polls | `date` as YYYY-MM-DD, or `dates`: 1 to 7 candidate days | Open poll with `dates` (201) |
| GET /groups/{gid}/polls | — | Visible polls, newest first |
| GET /polls/{pid} | — | Poll status and the viewer's own response |
| POST /polls/{pid}/responses | slots, activities, budgetMax, optional homeNodeId, `days` (subset of the poll's dates, default all) and `durationSlots` (4 to 16 half-hours, default none) | Updated poll, overwrites own previous answer |
| POST /polls/{pid}/close | Optional `withoutPending: true` | Creator only. Needs every current member's answer unless `withoutPending` is true. Those left out appear in `skippedIds` |
| POST /polls/{pid}/reopen | — | Organiser (`editorId`) only, on a closed poll. Keeps the answers so people can change them, and drops the plan and replies. 409 `open_poll_exists` if another poll is open |
| PUT /polls/{pid}/vote | option: position in `options`, or null | Your vote for a plan. 409 `vote_over` once the plan is final |
| POST /polls/{pid}/finalize | Optional option, to break a tie | Organiser only. Ends the vote with the leading plan. 409 `no_votes`, `tied_vote` or `not_leading` |
| POST /polls/{pid}/cancel | — | Poll creator or group admin. Drops the answers |
| PUT /polls/{pid}/rsvp | status: going, maybe or no | Updated poll with `rsvps` by user ID |
| GET /hangouts | — | Polls from all your chats, each with its `plan` and `groupName` |
| GET /polls/{pid}/recommendations | — | pollId, commonSlots, fallback, recommendations, diagnostics |
| GET /polls/{pid}/itinerary | — | pollId, stops, optional window and warnings |
| PATCH /polls/{pid}/itinerary | ops array, editor only | Updated itinerary |

## Time and display rules

- The creator offers one or more candidate days (`dates`, at most seven). Each member ticks the days they can make (`days`) and marks free half-hours once, which apply to every day they ticked. On close, the app looks for the plan that suits the most people who answered: free for the whole hangout, and with a place that is open and within budget. Everyone comes first, then ever smaller groups, but never half or fewer. Ties go to the earliest day, then the earliest start. `planWindow` is the time chosen and `leftOutIds` names anyone it doesn't suit. Without a plan, `date` is the first day everyone shares, or else the day of the busiest half-hour. Each member can also say how long they want to hang out (`durationSlots`, in half-hours). The group length is the shortest answer, reported as `durationSlots` on the poll. Shared runs must be at least that long (four half-hours if nobody answered), and W3 plans inside `planWindow`, while `commonSlots` lists the whole runs shared by the people the plan is for. Slot 0 begins at midnight IST. A range [24,38) means 12:00 to 19:00 with 38 excluded. Slot boundary 48 means 24:00.
- Use encodeSlots on selected **indices**. It returns a safe JSON number. JS bitwise operations on ordinary numbers lose the upper bits. Use decodeSlots to restore the 48-cell grid.
- The six tags are cafe, movie, park, gaming, food and shopping. Pick at least one. A zero mask means unavailable. Zero rupees permits free spots. Budget is per person per spot, with fare shown separately.
- For chat, open one live connection with `const stop = api.connect(onEvent, onStatus)`, described under [Live updates](#live-updates). `api.watchChat` still polls one chat every three seconds for simple clients. Merge messages by ID, preserve older pages and render text as text. Fetch older messages with api.messages(gid, nextBefore).
- Poll status includes answeredIds, pendingIds, createdBy, editorId, myResponse, status, commonSlots, fallback and timeZone. A new member joins the open poll. Leaving withdraws the open answer. If the poll creator leaves, control transfers. Closed answers stay frozen unless the organiser reopens the poll. Only current members who participated may see those results.
- Closing drafts up to three plans in `options`: other days first, then other hours, then other places. Each has date, window, spotId, stops, trips, leftOutIds, commonSlots and durationSlots, and all suit the same number of people. While `voting` is true, `votes` maps user IDs to positions, `voterIds` lists who can vote, and `plan` is null. RSVPs and itineraries answer 409 `still_voting`. The vote ends when more than half of the voters pick one plan, when everyone has voted and one plan leads, or when the organiser finalizes. `chosen` is then the winning position. If there is only one plan, it is chosen at once.
- Common windows need four consecutive half-hours. If no majority has one, fallback gives startSlot, endSlot and availableCount for the earliest best half-hour, or null if nobody is free. No recommendations are generated from a partial slot.
- Each recommendation has rank, spotId, spot, score and perUser keyed by user ID. Fares count as much as travel time in the score: the highest fare and, with double weight, the gap between the highest and lowest. The alternate engine still ranks without fares. Connect each path's **node IDs** on the map. Spot IDs belong to a separate namespace. Each path includes the source and destination. Results can contain fewer than three entries when filters are tight.
- The itinerary begins at W3's highest-ranked suggestion. Each stop provides spotId, startSlot and endSlot. Show W3 warnings if present. Use the actual stop IDs for edits. Move to the end by setting beforeSpotId to null. A batch succeeds together or rolls back.
- Example edit payload is `{"ops":[{"op":"move","spotId":34,"beforeSpotId":null}]}`. Removal uses `{"ops":[{"op":"remove","spotId":33}]}`. The final stop cannot be removed. The other W3 format `{"op":"move_before","spotId":34,"before":null}` also works.

## Messages

Send one of these to `POST /groups/{gid}/messages`. Any of them can add `replyTo` with a message ID. Add a random `clientId` too, so that a retry after a lost reply is not posted twice.

| To send | Body |
| --- | --- |
| Text | `{"text": "Dosa first?"}` |
| Photo, voice message or file | `{"mediaId": "...", "text": "optional caption", "fileName": "menu.pdf"}`, with `width` and `height`, or `seconds`, if known |
| Place | `{"spotId": 12}` |
| Quick vote | `{"question": {"text": "Which day?", "options": ["Sat", "Sun"], "multi": false}}` |
| Forward | `{"forwardOf": "<message ID>"}` |

Upload first with `POST /media`, sending the raw file as the body (10 MB at most). It returns the `id` to use as `mediaId`. `GET /media/{id}` returns the file to people who can see a chat it was sent in.

A message's `kind` is text, image, audio, file, spot, poll, hangout, plan or system. Kind `poll` is a quick vote. Kinds `hangout` and `plan` point to a hangout poll through `pollId`.

| Method and route | Body or query | Main response |
| --- | --- | --- |
| PATCH /groups/{gid}/messages/{mid} | text | Your own edited message |
| DELETE /groups/{gid}/messages/{mid} | `everyone=true` to delete for all | Empty success. Without it, only you stop seeing the message |
| PUT /groups/{gid}/messages/{mid}/reaction | emoji, or null to remove | Message |
| PUT /groups/{gid}/messages/{mid}/star | starred | Message |
| PUT /groups/{gid}/messages/{mid}/vote | options: list of option indexes | Message |
| GET /search | `q=text` or `starred=true` | Matching messages, newest first |
| GET /groups/{gid}/media | — | Photos and files in the chat |

## People and chats

| Method and route | Body or query | Main response |
| --- | --- | --- |
| GET /users | `q=di` | People whose username matches |
| PATCH /users/me | about, photoId, homeNodeId | Your profile |
| GET /users/{uid}/common-groups | — | Groups you are both in |
| POST /asks | username, optional groupId | Invites them to chat, or to the group. `chat` is set when a chat between you is already open, or they had invited you too. 409 already_invited or duplicate_member |
| GET /asks | — | Invites you sent or received that nobody has answered: id, fromId, fromName, toId, toName, groupId, groupName, sentAt |
| POST /asks/{id}/accept | — | The chat you joined. Only the person invited can accept |
| DELETE /asks/{id} | — | Declines an invite, or takes back one you sent (204) |
| PATCH /groups/{gid} | name, description, photoId | Admins only |
| DELETE /groups/{gid}/members/{uid} | — | Admins only |
| PUT /groups/{gid}/admins/{uid} | admin | Admins only. A group keeps at least one admin |
| POST /groups/{gid}/invite | `reset=true` for a new code | `code` |
| GET or POST /invites/{code} | — | Preview the group, or join it |
| PATCH /groups/{gid}/prefs | muted, pinned, archived | Only affects you |
| POST /groups/{gid}/read | messageId, or null for the newest | Marks the chat read |
| POST /groups/{gid}/clear | — | Clears the chat for you only |
| POST /groups/{gid}/typing | — | Tells the others you are typing |

A group's `invited` lists people who haven't accepted yet. A chat also carries `kind` (group or direct), `lastMessage`, `unread`, and `receipts` by user ID with the last `read` and `delivered` message numbers. Compare them with a message's `seq` to draw the ticks.

## Live updates

`GET /events` is a stream of server-sent events that stays open. It needs the usual `Authorization` header, so read it with `fetch` and not `EventSource`. `api.connect` does this and reconnects on its own.

| `type` | Carries |
| --- | --- |
| ready | Nothing. Sent after every connection: reload what is on screen |
| message | `message`, new or changed |
| messageGone | `groupId`, `id` |
| chat, chatGone, chatCleared | `chat`, or `groupId` |
| receipt | `groupId`, `userId`, `receipt` |
| typing | `groupId`, `userId` |
| person | `person`, with online and lastSeen |
| asks | `asks`, every open invite you sent or received |
| hangout | `poll` |

Events are sent only after the change has been saved.
