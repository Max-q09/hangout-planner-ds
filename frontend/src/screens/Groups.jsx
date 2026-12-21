import { useState } from "react";
import { useApp } from "../App.jsx";
import { go } from "../lib/router.js";
import { useLoad } from "../lib/useLoad.js";
import { lineColour } from "../lib/format.js";
import { Screen } from "../components/Screen.jsx";
import { Sheet } from "../components/Sheet.jsx";
import { Empty, ErrorNote, Gate } from "../components/States.jsx";
import { Icon } from "../components/Icon.jsx";
import { phoneUrl } from "../components/Qr.jsx";
import { PhoneLink, TokenSheet } from "./Signup.jsx";

export default function Groups() {
  const { api, session, signIn, signOut } = useApp();
  const [switching, setSwitching] = useState(false);
  // Refresh now and then, so a phone notices when a friend adds it to a group.
  const groups = useLoad(() => api.groups(), [api], { every: 5000 });
  const [creating, setCreating] = useState(false);
  const [phone, setPhone] = useState(false);
  const [account, setAccount] = useState(false);
  const url = phoneUrl();

  return (
    <Screen
      title="Groups"
      sub={`Signed in as ${session.user.username}`}
      actions={
        <>
          {url && (
            <button className="icon-btn desktop-only" onClick={() => setPhone(true)} aria-label="Open on a phone">
              <Icon name="qr" />
            </button>
          )}
          <button className="icon-btn" onClick={() => setAccount(true)} aria-label="Account">
            <Icon name="logout" />
          </button>
        </>
      }
      dock={
        <button className="btn primary wide" onClick={() => setCreating(true)}>
          New group
        </button>
      }
    >
      <Gate load={groups} label="Loading your groups">
        {(list) =>
          list.length === 0 ? (
            <Empty title="No groups yet">
              Create one, then add friends by their usernames. When someone adds you, the group appears here.
            </Empty>
          ) : (
            <ul className="group-list">
              {list.map((g) => (
                <li key={g.id}>
                  <button className="group-row" onClick={() => go(`/g/${g.id}`)}>
                    <Lines ids={g.memberIds} />
                    <span className="group-text">
                      <strong>{g.name}</strong>
                      <span>{g.members.map((m) => (m.id === session.user.id ? "you" : m.username)).join(", ")}</span>
                    </span>
                    {g.openPollId && <span className="badge">Poll open</span>}
                  </button>
                </li>
              ))}
            </ul>
          )
        }
      </Gate>
      {groups.data && <ErrorNote error={groups.error} compact />}

      <CreateSheet open={creating} onClose={() => setCreating(false)} />
      <Sheet open={phone} onClose={() => setPhone(false)} title="Open on a phone">
        {url && <PhoneLink url={url} />}
      </Sheet>
      <Sheet open={account} onClose={() => setAccount(false)} title="Account">
        <div className="sheet-form">
          <label className="field">
            <span>Your token</span>
            <textarea readOnly rows={2} value={session.token} onFocus={(e) => e.target.select()} />
            <small>
              Use it to sign in as {session.user.username} in another tab or browser. Without it, there's no way back
              into this account.
            </small>
          </label>
          <button
            className="btn ghost wide"
            onClick={() => {
              setAccount(false);
              setSwitching(true);
            }}
          >
            Sign in as someone else in this tab
          </button>
          <button className="btn danger wide" onClick={signOut}>
            Sign out
          </button>
        </div>
      </Sheet>
      <TokenSheet open={switching} onClose={() => setSwitching(false)} onDone={signIn} />
    </Screen>
  );
}

// A group's members as short parallel transit lines.
export function Lines({ ids }) {
  return (
    <span className="lines" aria-hidden="true">
      {ids.slice(0, 5).map((id) => (
        <i key={id} style={{ background: lineColour(id, ids) }} />
      ))}
    </span>
  );
}

function CreateSheet({ open, onClose }) {
  const { api } = useApp();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const g = await api.create(name.trim());
      go(`/g/${g.id}`);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }
  return (
    <Sheet open={open} onClose={onClose} title="New group">
      <form className="sheet-form" onSubmit={submit}>
        <label className="field">
          <span>Name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} placeholder="e.g. Saturday crew" />
        </label>
        <ErrorNote error={error} compact />
        <button className="btn primary wide" disabled={!name.trim() || busy}>
          {busy ? "Creating…" : "Create group"}
        </button>
      </form>
    </Sheet>
  );
}
