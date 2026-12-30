import { useState } from "react";
import { useApp } from "../lib/app.js";
import { explain } from "../lib/errors.js";
import { go } from "../lib/router.js";
import { Icon } from "./Icon.jsx";
import { Sheet } from "./Sheet.jsx";
import { ErrorNote } from "./States.jsx";

function UsernameInput({ value, onChange }) {
  return (
    <input
      value={value}
      onChange={(e) => onChange(e.target.value)}
      maxLength={32}
      placeholder="e.g. asha_k"
      aria-label="Username"
      autoCapitalize="off"
      autoComplete="off"
      autoCorrect="off"
      spellCheck="false"
    />
  );
}
const clean = (name) => name.trim().replace(/^@/, "");

// Invite one person by the exact username. Without a groupId it asks to chat.
export function InviteForm({ groupId = null, hint, onSent }) {
  const { api, notify } = useApp();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function send(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { chat } = await api.ask(clean(name), groupId);
      if (chat) go(`/g/${chat.id}`);
      else notify(`Invite sent to ${clean(name)}`);
      setName("");
      onSent?.();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="invite-form" onSubmit={send}>
      <label className="field">
        <span>Username</span>
        <UsernameInput value={name} onChange={(v) => (setName(v), setError(null))} />
        <small>{hint}</small>
      </label>
      <ErrorNote error={error} compact />
      <button className="btn primary wide" disabled={!clean(name) || busy}>
        {busy ? "Sending…" : "Send invite"}
      </button>
    </form>
  );
}

export function NewChat({ open, onClose }) {
  const [group, setGroup] = useState(false);
  const close = () => {
    onClose();
    setGroup(false);
  };
  return (
    <Sheet open={open} onClose={close} title={group ? "New group" : "New chat"}>
      {group ? (
        <NewGroup onDone={close} />
      ) : (
        <div className="sheet-form">
          <InviteForm hint="They get an invite. The chat opens when they accept." onSent={close} />
          <button className="btn ghost wide" onClick={() => setGroup(true)}>
            <Icon name="people" size={20} /> New group
          </button>
        </div>
      )}
    </Sheet>
  );
}

function NewGroup({ onDone }) {
  const { api, session, store, notify } = useApp();
  const [title, setTitle] = useState("");
  const [name, setName] = useState("");
  const [invited, setInvited] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  // Returns the list with the typed name added, or null if nobody has that username.
  async function withTyped() {
    const typed = clean(name).toLowerCase();
    if (!typed || invited.some((n) => n.toLowerCase() === typed)) return invited;
    if (typed === session.user.username.toLowerCase()) throw Object.assign(new Error("You're already in the group."), { status: 422 });
    const person = (await api.people(typed)).find((p) => p.username.toLowerCase() === typed);
    if (!person) throw Object.assign(new Error(), { code: "unknown_username" });
    return [...invited, person.username];
  }
  async function attempt(fn) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }
  const add = () =>
    attempt(async () => {
      setInvited(await withTyped());
      setName("");
    });
  const create = (e) => {
    e.preventDefault();
    attempt(async () => {
      const people = await withTyped();
      const chat = await api.create(title.trim());
      store.receive({ type: "chat", chat });
      // The group exists now, so one failed invite shouldn't hide it.
      const sent = await Promise.allSettled(people.map((n) => api.ask(n, chat.id)));
      const failed = people.filter((_, i) => sent[i].status === "rejected");
      if (failed.length) notify(`Couldn't invite ${failed.join(", ")}: ${explain(sent.find((s) => s.reason).reason)}`);
      else if (people.length) notify(people.length === 1 ? "Invite sent" : `${people.length} invites sent`);
      onDone();
      go(`/g/${chat.id}`);
    });
  };

  return (
    <form className="sheet-form" onSubmit={create}>
      <label className="field">
        <span>Group name</span>
        <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={80} placeholder="e.g. Saturday crew" />
      </label>
      <div className="field">
        <span>Invite by username</span>
        <div
          className="row"
          onKeyDown={(e) => {
            if (e.key !== "Enter" || e.target.tagName !== "INPUT") return;
            e.preventDefault();
            add();
          }}
        >
          <span className="grow">
            <UsernameInput value={name} onChange={(v) => (setName(v), setError(null))} />
          </span>
          <button type="button" className="btn ghost" disabled={!clean(name) || busy} onClick={add}>
            Add
          </button>
        </div>
        <small>They join when they accept. You can invite more people later.</small>
      </div>
      {invited.length > 0 && (
        <div className="picked">
          {invited.map((n) => (
            <button type="button" key={n} onClick={() => setInvited(invited.filter((x) => x !== n))} aria-label={`Remove ${n}`}>
              {n} <Icon name="close" size={14} />
            </button>
          ))}
        </div>
      )}
      <ErrorNote error={error} compact />
      <button className="btn primary wide" disabled={!title.trim() || busy}>
        {busy ? "One moment…" : "Create group"}
      </button>
    </form>
  );
}

// Invites waiting for an answer, at the top of the chat list.
export function InviteRows({ asks, me }) {
  const { api, store, notify } = useApp();
  const [busy, setBusy] = useState(null);
  if (!asks.length) return null;
  async function run(ask, fn) {
    setBusy(ask.id);
    try {
      await fn();
    } catch (e) {
      notify(explain(e));
      store.refresh();
    } finally {
      setBusy(null);
    }
  }
  const accept = (ask) =>
    run(ask, async () => {
      const chat = await api.acceptAsk(ask.id);
      store.receive({ type: "chat", chat });
      go(`/g/${chat.id}`);
    });
  const sorted = [...asks].sort((a, b) => (b.toId === me) - (a.toId === me));
  return (
    <>
      <h2 className="list-head">Invites</h2>
      <ul className="invites">
        {sorted.map((a) => {
          const mine = a.fromId === me;
          return (
            <li key={a.id}>
              <span>
                <strong>{mine ? a.toName : a.fromName}</strong>
                <small>
                  {mine
                    ? `Invited to ${a.groupName ?? "chat"}, no answer yet`
                    : a.groupName
                      ? `Invited you to ${a.groupName}`
                      : "Wants to chat with you"}
                </small>
              </span>
              <button className="btn ghost small" disabled={busy === a.id} onClick={() => run(a, () => api.declineAsk(a.id))}>
                {mine ? "Take back" : "Decline"}
              </button>
              {!mine && (
                <button className="btn primary small" disabled={busy === a.id} onClick={() => accept(a)}>
                  Accept
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </>
  );
}
