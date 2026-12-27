import { useState } from "react";
import { useApp } from "../lib/app.js";
import { useLoad } from "../lib/useLoad.js";
import { go } from "../lib/router.js";
import { Screen } from "../components/Screen.jsx";
import { ErrorNote, Gate } from "../components/States.jsx";

export default function Join({ code }) {
  const { api, store } = useApp();
  const load = useLoad(() => api.invitation(code), [api, code]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function join() {
    setBusy(true);
    try {
      const chat = await api.join(code);
      store.receive({ type: "chat", chat });
      go(`/g/${chat.id}`, { replace: true });
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  }
  return (
    <Screen back="/chats" title="Group invite">
      <Gate load={load} label="Opening the invite">
        {(g) => (
          <>
            <h2 className="page-title">{g.name}</h2>
            <p className="muted">{g.members === 1 ? "1 member" : `${g.members} members`}</p>
            <ErrorNote error={error} compact />
            <button className="btn primary wide" disabled={busy} onClick={g.joined ? () => go(`/g/${g.id}`, { replace: true }) : join}>
              {g.joined ? "Open the chat" : busy ? "Joining…" : "Join group"}
            </button>
          </>
        )}
      </Gate>
    </Screen>
  );
}
