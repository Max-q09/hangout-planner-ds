import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useApp } from "../App.jsx";
import { go } from "../lib/router.js";
import { useLoad } from "../lib/useLoad.js";
import { clock, dayList, lineColour, shortDate } from "../lib/format.js";
import { Screen } from "../components/Screen.jsx";
import { Sheet } from "../components/Sheet.jsx";
import { Empty, ErrorNote, Gate, Loading } from "../components/States.jsx";
import { Icon } from "../components/Icon.jsx";

export default function Chat({ gid }) {
  const { api, session } = useApp();
  const group = useLoad(() => api.group(gid), [api, gid], { every: 5000 });
  const polls = useLoad(() => api.polls(gid), [api, gid], { every: 4000 });
  const [members, setMembers] = useState(false);
  const [starting, setStarting] = useState(false);

  const g = group.data;
  const ids = g?.memberIds ?? [];
  const nameOf = (id) => g?.members.find((m) => m.id === id)?.username ?? "Former member";

  return (
    <Screen
      className="chat"
      back="/groups"
      title={g?.name ?? "Group"}
      sub={g ? `${g.members.length} ${g.members.length === 1 ? "member" : "members"}, tap for details` : " "}
      onTitle={g ? () => setMembers(true) : undefined}
      actions={
        g && (
          <button className="icon-btn" onClick={() => setMembers(true)} aria-label="Members">
            <Icon name="people" />
          </button>
        )
      }
      dock={g && <Composer gid={gid} />}
    >
      <Gate load={group} label="Opening the group">
        {() => (
          <>
            <PollBanner polls={polls} me={session.user.id} onStart={() => setStarting(true)} />
            <Messages gid={gid} me={session.user.id} ids={ids} nameOf={nameOf} />
          </>
        )}
      </Gate>

      {g && (
        <>
          <MembersSheet open={members} onClose={() => setMembers(false)} group={g} onChange={group.setData} />
          <StartSheet open={starting} onClose={() => setStarting(false)} gid={gid} />
        </>
      )}
    </Screen>
  );
}

function PollBanner({ polls, me, onStart }) {
  if (polls.data === undefined) return <div className="poll-banner placeholder" />;
  const latest = polls.data[0];
  if (!latest || latest.status === "cancelled")
    return (
      <div className="poll-banner">
        <div>
          <strong>Nothing planned yet</strong>
          <span>Start a poll to find a time and a spot.</span>
        </div>
        <button className="btn primary small" onClick={onStart}>
          Start hangout poll
        </button>
      </div>
    );
  if (latest.status === "open") {
    const total = latest.answeredIds.length + latest.pendingIds.length;
    const answered = latest.myResponse != null;
    return (
      <div className="poll-banner live">
        <div>
          <strong>Hangout poll for {dayList(latest.dates ?? [latest.date])}</strong>
          <span>
            {latest.answeredIds.length} of {total} answered
          </span>
        </div>
        <button
          className={`btn small ${answered ? "ghost" : "primary"}`}
          onClick={() => go(answered ? `/p/${latest.id}` : `/p/${latest.id}/answer`)}
        >
          {answered ? "See who's answered" : "Answer poll"}
        </button>
      </div>
    );
  }
  return (
    <div className="poll-banner done">
      <div>
        <strong>Plan for {shortDate(latest.date)} is ready</strong>
        <button className="link" onClick={onStart}>
          Start a new poll
        </button>
      </div>
      <button className="btn primary small" onClick={() => go(`/p/${latest.id}/results`)}>
        See plan
      </button>
    </div>
  );
}

function Messages({ gid, me, ids, nameOf }) {
  const { api } = useApp();
  const [list, setList] = useState(null);
  const [older, setOlder] = useState(null);
  const [error, setError] = useState(null);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const anchor = useRef(null);
  const stick = useRef(true);

  // Poll the newest page every three seconds after each request finishes, merging by ID.
  useEffect(() => {
    let alive = true;
    let timer;
    let first = true;
    async function tick() {
      try {
        const page = await api.messages(gid);
        if (!alive) return;
        setError(null);
        if (first) setOlder(page.nextBefore);
        first = false;
        stick.current = innerHeight + scrollY >= document.documentElement.scrollHeight - 140;
        setList((cur) => {
          if (!cur) return page.messages;
          const seen = new Set(cur.map((m) => m.id));
          const fresh = page.messages.filter((m) => !seen.has(m.id));
          return fresh.length ? [...cur, ...fresh] : cur;
        });
      } catch (e) {
        if (alive) setError(e);
        if ([401, 403, 404].includes(e.status)) return;
      }
      if (alive) timer = setTimeout(tick, 3000);
    }
    tick();
    const sent = (e) => {
      if (e.detail.groupId !== gid) return;
      stick.current = true;
      setList((cur) => (cur && !cur.some((m) => m.id === e.detail.id) ? [...cur, e.detail] : cur));
    };
    addEventListener("chat:sent", sent);
    return () => {
      alive = false;
      clearTimeout(timer);
      removeEventListener("chat:sent", sent);
    };
  }, [api, gid]);

  useLayoutEffect(() => {
    if (anchor.current != null) {
      scrollTo(0, document.documentElement.scrollHeight - anchor.current);
      anchor.current = null;
    } else if (stick.current) {
      scrollTo({ top: document.documentElement.scrollHeight, behavior: list?.length > 0 ? "smooth" : "auto" });
    }
  }, [list]);

  async function loadOlder() {
    setLoadingOlder(true);
    try {
      const page = await api.messages(gid, older);
      anchor.current = document.documentElement.scrollHeight - scrollY;
      stick.current = false;
      setOlder(page.nextBefore);
      setList((cur) => {
        const seen = new Set(cur.map((m) => m.id));
        return [...page.messages.filter((m) => !seen.has(m.id)), ...cur];
      });
    } catch (e) {
      setError(e);
    } finally {
      setLoadingOlder(false);
    }
  }

  if (!list) return error ? <ErrorNote error={error} /> : <Loading label="Loading messages" />;
  return (
    <div className="messages">
      {older && (
        <button className="btn ghost small older" onClick={loadOlder} disabled={loadingOlder}>
          {loadingOlder ? "Loading…" : "Load older messages"}
        </button>
      )}
      {list.length === 0 && (
        <Empty title="No messages yet">Say hello, or start a poll to plan something.</Empty>
      )}
      <ol>
        {list.map((m, i) => {
          const mine = m.senderId === me;
          const head = i === 0 || list[i - 1].senderId !== m.senderId;
          return (
            <li key={m.id} className={`msg ${mine ? "mine" : ""} ${head ? "head" : ""}`}>
              {!mine && <i className="rail" style={{ background: lineColour(m.senderId, ids) }} />}
              <div className="bubble">
                {!mine && head && (
                  <b className="who" style={{ color: lineColour(m.senderId, ids) }}>
                    {nameOf(m.senderId)}
                  </b>
                )}
                <p>{m.text}</p>
                <time dateTime={m.sentAt}>{clock(m.sentAt)}</time>
              </div>
            </li>
          );
        })}
      </ol>
      {error && <ErrorNote error={error} compact />}
    </div>
  );
}

function Composer({ gid }) {
  const { api } = useApp();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function submit(e) {
    e.preventDefault();
    const body = text.trim();
    if (!body) return;
    setBusy(true);
    setError(null);
    try {
      const m = await api.send(gid, body);
      setText("");
      dispatchEvent(new CustomEvent("chat:sent", { detail: m }));
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="composer" onSubmit={submit}>
      {error && <ErrorNote error={error} compact />}
      <div className="composer-row">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Message"
          maxLength={2000}
          aria-label="Message"
          enterKeyHint="send"
        />
        <button className="btn primary round" disabled={!text.trim() || busy} aria-label="Send">
          <Icon name="send" />
        </button>
      </div>
    </form>
  );
}

function MembersSheet({ open, onClose, group, onChange }) {
  const { api, session, notify } = useApp();
  const [username, setUsername] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [confirmLeave, setConfirmLeave] = useState(false);

  async function add(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const g = await api.add(group.id, username.trim());
      onChange(g);
      notify(`Added ${username.trim()}`);
      setUsername("");
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }
  async function leave() {
    if (!confirmLeave) return setConfirmLeave(true);
    setBusy(true);
    try {
      await api.leave(group.id);
      notify(`Left ${group.name}`);
      go("/groups");
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <Sheet open={open} onClose={onClose} title={group.name}>
      <div className="sheet-form">
        <ul className="member-list">
          {group.members.map((m) => (
            <li key={m.id}>
              <i style={{ background: lineColour(m.id, group.memberIds) }} />
              <span>{m.username}</span>
              {m.id === session.user.id && <small>you</small>}
              {m.id === group.createdBy && m.id !== session.user.id && <small>created the group</small>}
            </li>
          ))}
        </ul>
        <form onSubmit={add} className="inline-form">
          <label className="field">
            <span>Add a friend</span>
            <div className="inline-row">
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value.replace(/\s/g, ""))}
                placeholder="Their username"
                autoCapitalize="off"
                autoComplete="off"
                spellCheck="false"
              />
              <button className="btn primary" disabled={!username.trim() || busy}>
                Add
              </button>
            </div>
          </label>
        </form>
        <ErrorNote error={error} compact />
        <button className={`btn wide ${confirmLeave ? "danger" : "ghost"}`} onClick={leave} disabled={busy}>
          {confirmLeave ? `Tap again to leave ${group.name}` : "Leave group"}
        </button>
      </div>
    </Sheet>
  );
}

const iso = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
// The next 14 days to offer, starting tomorrow.
function upcoming() {
  return Array.from({ length: 14 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() + i + 1);
    return iso(d);
  });
}
// A weekend is the usual hangout, so start with the next Saturday and Sunday ticked.
const weekend = (days) => {
  const sat = days.find((d) => new Date(d + "T00:00:00").getDay() === 6);
  return sat ? days.filter((d) => new Date(d + "T00:00:00").getDay() === 6 || new Date(d + "T00:00:00").getDay() === 0).slice(0, 2) : days.slice(0, 1);
};
const MAX_DAYS = 7;

function StartSheet({ open, onClose, gid }) {
  const { api } = useApp();
  const days = upcoming();
  const [picked, setPicked] = useState(() => new Set(weekend(days)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const p = await api.start(gid, days.filter((d) => picked.has(d)));
      go(`/p/${p.id}/answer`);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }
  return (
    <Sheet open={open} onClose={onClose} title="Start a hangout poll">
      <form className="sheet-form" onSubmit={submit}>
        <div className="field">
          <span>Which days could work?</span>
          <div className="chips small" role="group" aria-label="Days to offer">
            {days.map((d) => (
              <button
                type="button"
                key={d}
                className={`chip ${picked.has(d) ? "on" : ""}`}
                aria-pressed={picked.has(d)}
                onClick={() =>
                  setPicked((cur) => {
                    const n = new Set(cur);
                    if (n.has(d)) n.delete(d);
                    else if (n.size < MAX_DAYS) n.add(d);
                    return n;
                  })
                }
              >
                {shortDate(d)}
              </button>
            ))}
          </div>
          <small>
            Offer up to {MAX_DAYS} days. Everyone says which they can make and how long to hang out. The plan uses the
            first day that suits everyone. You close the poll once they've all answered.
          </small>
        </div>
        <ErrorNote error={error} compact />
        <button className="btn primary wide" disabled={picked.size === 0 || busy}>
          {busy ? "Starting…" : "Start poll"}
        </button>
      </form>
    </Sheet>
  );
}

