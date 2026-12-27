import { useEffect, useMemo, useState } from "react";
import { useApp } from "../lib/app.js";
import { useChats } from "../lib/store.js";
import { lastSeen, rupees, span, TAG_LABEL, TAGS } from "../lib/format.js";
import { Avatar, ChatAvatar } from "./Avatar.jsx";
import { Icon } from "./Icon.jsx";
import { Sheet } from "./Sheet.jsx";
import { ErrorNote } from "./States.jsx";

export function SearchField({ value, onChange, label, autoFocus }) {
  return (
    <label className="search">
      <Icon name="search" size={19} />
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={label}
        aria-label={label}
        autoFocus={autoFocus}
        autoCapitalize="off"
        autoComplete="off"
        spellCheck="false"
      />
      {value && (
        <button type="button" onClick={() => onChange("")} aria-label="Clear search">
          <Icon name="close" size={17} />
        </button>
      )}
    </label>
  );
}

// Search results from the server, a moment after typing stops. Late answers are dropped.
export function useSearch(fetcher, query, enabled = true) {
  const [state, setState] = useState({ list: null, error: null });
  useEffect(() => {
    if (!enabled) return setState({ list: null, error: null });
    let alive = true;
    const t = setTimeout(
      () =>
        fetcher(query).then(
          (list) => alive && setState({ list, error: null }),
          (error) => alive && setState({ list: [], error }),
        ),
      query ? 200 : 0,
    );
    return () => {
      alive = false;
      clearTimeout(t);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, enabled]);
  return state;
}

// Tap people to pick them. With onPick a single tap is the whole choice.
export function PeoplePicker({ open, exclude = [], picked, onToggle, onPick }) {
  const { api } = useApp();
  const [q, setQ] = useState("");
  const { list, error } = useSearch((x) => api.people(x), q.trim(), open);
  const people = (list ?? []).filter((p) => !exclude.includes(p.id));
  return (
    <div className="picker">
      <SearchField value={q} onChange={setQ} label="Search by username" />
      {picked?.length > 0 && (
        <div className="picked">
          {picked.map((p) => (
            <button type="button" key={p.id} onClick={() => onToggle(p)} aria-label={`Remove ${p.username}`}>
              {p.username} <Icon name="close" size={14} />
            </button>
          ))}
        </div>
      )}
      <ErrorNote error={error} compact />
      <ul className="people">
        {people.map((p) => {
          const on = picked?.some((x) => x.id === p.id);
          return (
            <li key={p.id}>
              <button type="button" className="person" aria-pressed={picked ? on : undefined} onClick={() => (onPick ? onPick(p) : onToggle(p))}>
                <Avatar id={p.id} name={p.username} photoId={p.photoId} size={42} online={p.online} />
                <span>
                  <strong>{p.username}</strong>
                  <small>{p.about || lastSeen(p)}</small>
                </span>
                {picked && <i className={`check ${on ? "on" : ""}`}>{on && <Icon name="check" size={15} />}</i>}
              </button>
            </li>
          );
        })}
      </ul>
      {list && !people.length && !error && (
        <p className="muted">{q ? `No one here is called “${q}”.` : "No one else has signed up yet."}</p>
      )}
    </div>
  );
}

export function SpotSheet({ open, onClose, onPick }) {
  const { map } = useApp();
  const [q, setQ] = useState("");
  const [tag, setTag] = useState(null);
  const spots = useMemo(() => {
    const text = q.trim().toLowerCase();
    return (map.data?.spots ?? [])
      .filter((s) => (!tag || s.tags.includes(tag)) && `${s.name} ${s.area}`.toLowerCase().includes(text))
      .sort((a, b) => a.name.localeCompare(b.name));
  }, [map.data, q, tag]);
  return (
    <Sheet open={open} onClose={onClose} title="Share a place">
      <div className="sheet-form">
        <SearchField value={q} onChange={setQ} label="Search places or areas" />
        <div className="chips small">
          {TAGS.map((t) => (
            <button key={t} className={`chip ${tag === t ? "on" : ""}`} aria-pressed={tag === t} onClick={() => setTag(tag === t ? null : t)}>
              {TAG_LABEL[t]}
            </button>
          ))}
        </div>
        <ul className="people">
          {spots.map((s) => (
            <li key={s.id}>
              <button className="person" onClick={() => onPick(s.id)}>
                <span>
                  <strong>{s.name}</strong>
                  <small>
                    {s.tags.map((t) => TAG_LABEL[t]).join(", ")} in {s.area}, open {span(s.opensAt, s.closesAt)}
                  </small>
                </span>
                <b className="num">{rupees(s.priceLevel)}</b>
              </button>
            </li>
          ))}
        </ul>
        {!spots.length && <p className="muted">No place matches. Try another name or activity.</p>}
      </div>
    </Sheet>
  );
}

export function VoteSheet({ open, onClose, onSend }) {
  const [text, setText] = useState("");
  const [options, setOptions] = useState(["", ""]);
  const [multi, setMulti] = useState(false);
  useEffect(() => {
    if (!open) return;
    setText("");
    setOptions(["", ""]);
    setMulti(false);
  }, [open]);
  const filled = options.map((o) => o.trim()).filter(Boolean);
  const repeated = new Set(filled.map((o) => o.toLowerCase())).size !== filled.length;
  const change = (i, v) =>
    setOptions((cur) => {
      const next = cur.map((o, j) => (j === i ? v : o));
      if (next.length < 8 && next.every((o) => o.trim())) next.push("");
      return next;
    });
  return (
    <Sheet open={open} onClose={onClose} title="Quick vote">
      <form
        className="sheet-form"
        onSubmit={(e) => {
          e.preventDefault();
          onSend({ text: text.trim(), options: filled, multi });
        }}
      >
        <label className="field">
          <span>Question</span>
          <input value={text} onChange={(e) => setText(e.target.value)} maxLength={200} placeholder="e.g. Biryani or dosa?" />
        </label>
        <div className="field">
          <span>Options</span>
          {options.map((o, i) => (
            <input key={i} value={o} onChange={(e) => change(i, e.target.value)} maxLength={80} placeholder={`Option ${i + 1}`} aria-label={`Option ${i + 1}`} />
          ))}
          {repeated && <small>Two options are the same.</small>}
        </div>
        <Toggle on={multi} onChange={setMulti}>
          Allow more than one answer
        </Toggle>
        <button className="btn primary wide" disabled={!text.trim() || filled.length < 2 || repeated}>
          Send vote
        </button>
      </form>
    </Sheet>
  );
}

export function Toggle({ on, onChange, children }) {
  return (
    <label className="toggle">
      <span>{children}</span>
      <input type="checkbox" role="switch" checked={on} onChange={(e) => onChange(e.target.checked)} />
      <i aria-hidden="true" />
    </label>
  );
}

export function ForwardSheet({ message, onClose, onForward }) {
  const { store } = useApp();
  const { chats } = useChats(store);
  const [q, setQ] = useState("");
  const [to, setTo] = useState([]);
  useEffect(() => {
    setTo([]);
    setQ("");
  }, [message]);
  const list = [...chats.values()]
    .filter((c) => c.name.toLowerCase().includes(q.trim().toLowerCase()))
    .sort((a, b) => (b.lastMessage?.sentAt ?? "").localeCompare(a.lastMessage?.sentAt ?? ""));
  return (
    <Sheet open={Boolean(message)} onClose={onClose} title="Forward to">
      <div className="sheet-form">
        <SearchField value={q} onChange={setQ} label="Search chats" />
        <ul className="people">
          {list.map((c) => {
            const on = to.includes(c.id);
            return (
              <li key={c.id}>
                <button className="person" aria-pressed={on} onClick={() => setTo(on ? to.filter((x) => x !== c.id) : [...to, c.id])}>
                  <ChatAvatar chat={c} size={42} />
                  <span>
                    <strong>{c.name}</strong>
                  </span>
                  <i className={`check ${on ? "on" : ""}`}>{on && <Icon name="check" size={15} />}</i>
                </button>
              </li>
            );
          })}
        </ul>
        <button className="btn primary wide sticky" disabled={!to.length} onClick={() => onForward(message, to)}>
          {to.length > 1 ? `Forward to ${to.length} chats` : "Forward"}
        </button>
      </div>
    </Sheet>
  );
}
