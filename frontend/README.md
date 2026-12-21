# Hangout UI (Workstream 1)

A React app for phones that covers all eight PRD screens: sign-up, groups, chat, the poll form, poll status, results, the routes map and the itinerary. It only shows what the API returns. Ranking, routing and free-time logic stay in W2 and W3.

## Three-phone demo

1. Put the laptop and the phones on the same network. A phone hotspot is the safest choice, because college Wi-Fi often stops devices from reaching each other.
2. Double-click `RUN_DEMO.cmd` in the repository root. It starts the API in its own window, builds the UI and prints a QR code.
3. Each phone scans the QR code. If Windows Firewall asks, allow Node.js, including on public networks (hotspots are often treated as public).
4. On the phones:
   - Everyone signs up and picks a home.
   - One person creates a group and adds the others.
   - That person starts a poll by ticking the days that could work, and everyone answers: days they can make, how long to hang out, free time, activities and budget.
   - The poll's creator taps **Close and plan**.
   - All phones move to the results.

The poll can't close until every member has answered, so give the demo group only the people holding phones. For results, the answers need a free stretch in common on one of the offered days that is as long as the shortest length anyone picked (at least two hours), and budgets that a spot can fit.

Demo data is saved in `w2/local/demo.json`. Delete that file while the API is stopped to start again with nobody signed up.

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
- **Sign-in.** Each browser stores its own token in `localStorage`. Seeded users can sign in with a token printed by `python -m w2.seed`. A private window on the laptop gives you an extra user.
- **Live updates.** Chat refreshes every 3 s. Poll status, the group and the itinerary refresh every 3–5 s, so other phones follow along without reloading.

| Screen | Route | File |
| --- | --- | --- |
| Sign-up | `#/` | `src/screens/Signup.jsx` |
| Groups | `#/groups` | `src/screens/Groups.jsx` |
| Group chat | `#/g/:groupId` | `src/screens/Chat.jsx` |
| Poll form | `#/p/:pollId/answer` | `src/screens/PollForm.jsx` |
| Poll status | `#/p/:pollId` | `src/screens/PollStatus.jsx` |
| Results | `#/p/:pollId/results` | `src/screens/Results.jsx` |
| Routes map | `#/p/:pollId/map` | `src/screens/MapView.jsx` |
| Itinerary | `#/p/:pollId/plan` | `src/screens/Itinerary.jsx` |
