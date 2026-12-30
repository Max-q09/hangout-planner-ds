import { useMemo, useState } from "react";
import { useApp } from "../lib/app.js";
import { useChats } from "../lib/store.js";
import { go } from "../lib/router.js";
import { explain } from "../lib/errors.js";
import { listTime, preview } from "../lib/format.js";
import { ChatAvatar } from "../components/Avatar.jsx";
import { Icon } from "../components/Icon.jsx";
import { Ticks } from "../components/Message.jsx";
import { InviteRows, NewChat } from "../components/Invites.jsx";
import { SearchField, useSearch } from "../components/Pickers.jsx";
import { MenuItem, Popover, usePress } from "../components/Popover.jsx";
import { Empty, ErrorNote, Loading } from "../components/States.jsx";

const FILTERS = [
  ["all", "All"],
  ["unread", "Unread"],
  ["group", "Groups"],
  ["direct", "Direct"],
];

const latest = (c) => c.lastMessage?.sentAt ?? "";

export default function ChatList({ current }) {
  const { api, session, store, notify } = useApp();
  const { chats, polls, asks, loaded, error, status, typing } = useChats(store);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all");
  const [archive, setArchive] = useState(false);
  const [creating, setCreating] = useState(false);
  const [menu, setMenu] = useState(null);
  const me = session.user.id;
  const query = q.trim();
  const found = useSearch((x) => api.search(x), query, query.length > 1);

  const all = useMemo(
    () => [...chats.values()].sort((a, b) => b.pinned - a.pinned || latest(b).localeCompare(latest(a))),
    [chats],
  );
  const archived = all.filter((c) => c.archived);
  const shown = query
    ? all.filter((c) => c.name.toLowerCase().includes(query.toLowerCase()))
    : all.filter((c) => c.archived === archive && (filter === "all" || (filter === "unread" ? c.unread > 0 : c.kind === filter)));

  async function change(chat, prefs) {
    setMenu(null);
    try {
      await api.prefs(chat.id, prefs);
    } catch (e) {
      notify(explain(e));
    }
  }
  const messages = found.list ?? [];

  return (
    <div className="screen list-screen">
      <header className="bar">
        <div className="bar-title">
          <h1>{archive ? "Archived" : "Chats"}</h1>
          {status !== "live" && loaded && <p>{status === "offline" ? "Can't reach the server. Trying again…" : "Connecting…"}</p>}
        </div>
        <button className="icon-btn" onClick={() => setCreating(true)} aria-label="New chat">
          <Icon name="edit" />
        </button>
      </header>
      <div className="list-tools">
        <SearchField value={q} onChange={setQ} label="Search chats and messages" />
        {!query && !archive && all.length > 4 && (
          <div className="chips small">
            {FILTERS.map(([key, label]) => (
              <button key={key} className={`chip ${filter === key ? "on" : ""}`} aria-pressed={filter === key} onClick={() => setFilter(key)}>
                {label}
              </button>
            ))}
          </div>
        )}
      </div>
      <main className="body flush">
        {!loaded && !error && <Loading label="Loading your chats" />}
        {!loaded && error && <ErrorNote error={error} retry={() => store.refresh()} />}
        {archive && !query && (
          <button className="list-link" onClick={() => setArchive(false)}>
            <Icon name="back" size={19} /> All chats
          </button>
        )}
        {!archive && !query && archived.length > 0 && (
          <button className="list-link" onClick={() => setArchive(true)}>
            <Icon name="archive" size={19} /> Archived <span className="num">{archived.length}</span>
          </button>
        )}
        {!archive && !query && <InviteRows asks={asks} me={me} />}
        {query && shown.length > 0 && <h2 className="list-head">Chats</h2>}
        <ul className="chat-list">
          {shown.map((c) => (
            <ChatRow
              key={c.id}
              chat={c}
              me={me}
              on={c.id === current}
              poll={c.openPollId ? polls.get(c.openPollId) : null}
              typing={typing.get(c.id)}
              onMenu={(at) => setMenu({ chat: c, at })}
            />
          ))}
        </ul>
        {loaded && !query && shown.length === 0 && !(asks.length && !all.length) && (
          <Empty
            title={all.length ? (archive ? "Nothing archived" : "Nothing here") : "No chats yet"}
            action={
              !all.length && (
                <button className="btn primary" onClick={() => setCreating(true)}>
                  Start a chat
                </button>
              )
            }
          >
            {all.length ? "Chats show up here when they match." : "Invite a friend by username, or make a group and plan something together."}
          </Empty>
        )}
        {query && (
          <>
            <MessageHits list={messages} />
            <ErrorNote error={found.error} compact />
            {found.list && !found.error && !shown.length && !messages.length && (
              <Empty title="No results">Nothing matches “{query}”.</Empty>
            )}
          </>
        )}
      </main>

      <Popover at={menu?.at} onClose={() => setMenu(null)} label="Chat options">
        {menu && (
          <>
            <MenuItem icon="pin" onClick={() => change(menu.chat, { pinned: !menu.chat.pinned })}>
              {menu.chat.pinned ? "Unpin" : "Pin to the top"}
            </MenuItem>
            <MenuItem icon="mute" onClick={() => change(menu.chat, { muted: !menu.chat.muted })}>
              {menu.chat.muted ? "Unmute" : "Mute"}
            </MenuItem>
            <MenuItem icon="archive" onClick={() => change(menu.chat, { archived: !menu.chat.archived })}>
              {menu.chat.archived ? "Unarchive" : "Archive"}
            </MenuItem>
            {menu.chat.unread > 0 && (
              <MenuItem
                icon="ticks"
                onClick={() => {
                  setMenu(null);
                  api.read(menu.chat.id).catch((e) => notify(explain(e)));
                }}
              >
                Mark as read
              </MenuItem>
            )}
          </>
        )}
      </Popover>
      <NewChat open={creating} onClose={() => setCreating(false)} />
    </div>
  );
}

function ChatRow({ chat, me, on, poll, typing, onMenu }) {
  const { spotsById } = useApp();
  const press = usePress(onMenu);
  const m = chat.lastMessage;
  const typists = [...(typing?.keys() ?? [])].map((u) => chat.members.find((x) => x.id === u)?.username).filter(Boolean);
  const toAnswer = poll && !poll.answeredIds.includes(me);
  const who = m && m.kind !== "system" && chat.kind === "group" ? (m.senderId === me ? "You: " : `${m.senderName}: `) : "";
  return (
    <li>
      <button className={`chat-row ${on ? "on" : ""} ${chat.unread ? "unread" : ""}`} onClick={() => go(`/g/${chat.id}`)} {...press}>
        <ChatAvatar chat={chat} showOnline />
        <span className="chat-text">
          <strong>{chat.name}</strong>
          {typists.length ? (
            <span className="typing">{chat.kind === "direct" ? "typing…" : `${typists[0]} is typing…`}</span>
          ) : (
            <span>
              {m && m.senderId === me && !m.deleted && m.kind !== "system" && <Ticks chat={chat} message={m} me={me} />}
              {m ? who + preview(m, spotsById) : "No messages yet"}
            </span>
          )}
        </span>
        <span className="chat-side">
          <time>{m && listTime(m.sentAt)}</time>
          <span>
            {chat.muted && <Icon name="mute" size={16} />}
            {chat.pinned && <Icon name="pin" size={16} />}
            {toAnswer && <b className="badge">Poll</b>}
            {chat.unread > 0 && <b className={`count ${chat.muted ? "quiet" : ""}`}>{chat.unread > 99 ? "99+" : chat.unread}</b>}
          </span>
        </span>
      </button>
    </li>
  );
}

export function MessageHits({ list }) {
  const { store, session, spotsById } = useApp();
  const { chats } = useChats(store);
  if (!list.length) return null;
  return (
    <>
      <h2 className="list-head">Messages</h2>
      <ul className="chat-list">
        {list.map((m) => (
          <li key={m.id}>
            <button className="chat-row hit" onClick={() => go(`/g/${m.groupId}?at=${m.id}`)}>
              <span className="chat-text">
                <strong>{chats.get(m.groupId)?.name}</strong>
                <span>
                  {m.senderId === session.user.id ? "You" : m.senderName}: {preview(m, spotsById)}
                </span>
              </span>
              <span className="chat-side">
                <time>{listTime(m.sentAt)}</time>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}
