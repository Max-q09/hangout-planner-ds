# Hangout UI (Workstream 1)

A messenger for phones and laptops with hangout planning built into each chat. It covers all eight PRD screens. On a wide window the chat list stays beside the open chat. The app only shows what the API returns. Ranking, routing and free-time logic stay in W2 and W3.

## Three-phone demo

1. Put the laptop and the phones on the same network. A phone hotspot is the safest choice, because college Wi-Fi often stops devices from reaching each other.
2. Double-click `RUN_DEMO.cmd` in the repository root. It starts the API in its own window, builds the UI and prints a QR code.
3. Each phone scans the QR code. If Windows Firewall asks, allow Node.js, including on public networks (hotspots are often treated as public).
4. On the phones:
   - Everyone signs up and picks a home.
   - One person creates a group and invites the others by username, or shares the group's invite link.
   - Chat: send messages, photos, places and quick votes.
   - Someone taps **Plan** and starts a poll by ticking the days that could work, and everyone answers: days they can make, how long to hang out, free time, activities and budget.
   - The poll's creator taps **Close and plan**, or **Plan without waiting** if someone hasn't answered.
   - Up to three plans appear in the chat and everyone votes. More than half for one plan settles it, or the creator taps **Finish now**.
   - The chosen plan appears in the chat, and everyone says if they're going.
   - To change answers after that, the creator opens the plan and taps **Let people change answers**.

For results, more than half of the people who answered need a free stretch in common on one of the offered days that is as long as the shortest length anyone picked (at least two hours), and budgets that a spot can fit. The app plans for everyone if it can, and otherwise for the largest majority.

Demo data is saved in `w2/local/demo.json`, with photos and files in `w2/local/demo-media/`. Delete both while the API is stopped to start again with nobody signed up.

Phones open the app over plain `http`, and browsers only allow the microphone and notifications on `https` or on the laptop itself. Voice messages and notifications therefore work on the laptop at `localhost`, and are hidden on phones.

## Development

```sh
cd frontend
npm install
npm run dev        # real API: also run `python -m uvicorn w2.api:app` from the repo root
npm run dev:mock   # no backend: sample friends answer polls in the browser
```

Both dev servers listen on the network as well, so a phone can open the address Vite prints.

## How it fits together

- **One address for phones.** Vite serves the UI on port 5173 and passes `/api/*` to FastAPI on `127.0.0.1:8000`. Phones never talk to port 8000, so no CORS or backend changes are needed.
- **Mock or real.** `VITE_API_MODE=mock` (see `.env.mock`) swaps the client in `src/api/index.js` for `src/api/mock.js`. The mock returns the same shapes as the real API. Its ranking is only a rough stand-in for W3's.
- **API client.** `src/api/w2-client.js` is a copy of W2's `docs/w2-client.mjs`. Keep the two in sync.
- **Sign-in.** People sign up or sign in with a username and password. Each browser then stores its own token in `localStorage`, never the password. Seeded users share one password, printed by `python -m w2.seed`. A private window on the laptop gives you an extra user.
- **Live updates.** `src/lib/store.js` holds one open connection to the server and everything it sends: chats, messages, ticks, typing and polls. If the connection drops, it reconnects, reloads what is on screen and sends anything that was waiting.

| Screen | Route | File |
| --- | --- | --- |
| Sign up and sign in | `#/` | `src/screens/Signup.jsx` |
| Chats | `#/chats` | `src/screens/ChatList.jsx` |
| Hangouts | `#/hangouts` | `src/screens/Hangouts.jsx` |
| Profile and settings | `#/you` | `src/screens/You.jsx` |
| Chat | `#/g/:groupId` | `src/screens/Chat.jsx` |
| Chat info | `#/g/:groupId/info` | `src/screens/ChatInfo.jsx` |
| Join by invite | `#/join/:code` | `src/screens/Join.jsx` |
| Poll form | `#/p/:pollId/answer` | `src/screens/PollForm.jsx` |
| Poll status | `#/p/:pollId` | `src/screens/PollStatus.jsx` |
| Results | `#/p/:pollId/results` | `src/screens/Results.jsx` |
| Routes map | `#/p/:pollId/map` | `src/screens/MapView.jsx` |
| Itinerary | `#/p/:pollId/plan` | `src/screens/Itinerary.jsx` |
