import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useApp } from "../lib/app.js";
import { useChats } from "../lib/store.js";
import { go } from "../lib/router.js";
import { explain } from "../lib/errors.js";
import { QUICK } from "../lib/emoji.js";
import { save, useMedia } from "../lib/media.js";
import { dayList, dayName, daysAgo, lastSeen, lineColour, names, progress, shortDate, slotStart, todayIso } from "../lib/format.js";
import { Avatar, ChatAvatar } from "../components/Avatar.jsx";
import { CityMap } from "../components/CityMap.jsx";
import { Composer, EmojiGrid } from "../components/Composer.jsx";
import { needsVote } from "../components/PlanVote.jsx";
import { Icon } from "../components/Icon.jsx";
import { Message } from "../components/Message.jsx";
import { ForwardSheet } from "../components/Pickers.jsx";
import { MenuItem, Popover } from "../components/Popover.jsx";
import { Sheet } from "../components/Sheet.jsx";
import { StartHangout } from "../components/StartHangout.jsx";
import { Empty, ErrorNote, Loading } from "../components/States.jsx";

export default function Chat({ gid, focus }) {
  const { store, map } = useApp();
  const state = useChats(store);
  const chat = state.chats.get(gid);
  const thread = state.threads.get(gid);
  const [error, setError] = useState(null);
  const [starting, setStarting] = useState(false);
  const [mode, setMode] = useState(null);
  const threadRef = useRef();

  useEffect(() => {
    setError(null);
    store.open(gid).catch(setError);
  }, [store, gid]);

  if (!chat)
    return (
      <div className="screen chat">
        <header className="bar">
          <BackButton />
        </header>
        <main className="body">
          {!state.loaded && !state.error ? (
            <Loading label="Opening the chat" />
          ) : state.error ? (
            <ErrorNote error={state.error} retry={() => store.refresh()} />
          ) : (
            <Empty title="You're not in this chat">You may have left it, or been removed.</Empty>
          )}
        </main>
      </div>
    );

  return (
    <div className="screen chat">
      <header className="bar">
        <BackButton />
        <button className="chat-title" onClick={() => go(`/g/${gid}/info`)}>
          <ChatAvatar chat={chat} size={40} showOnline />
          <span>
            <strong>{chat.name}</strong>
            <Subtitle chat={chat} typing={state.typing.get(gid)} status={state.status} />
          </span>
        </button>
        <button className="btn ghost small plan-btn" onClick={() => setStarting(true)}>
          <Icon name="route" size={18} /> Plan
        </button>
      </header>
      <HangoutBanner chat={chat} polls={state.polls} onJump={(id) => threadRef.current?.(id)} />
      <div className="chat-main">
        <div className="wallpaper" aria-hidden="true">
          {map.data && <CityMap map={map.data} labels={false} />}
        </div>
        {thread ? (
          <Thread key={gid} chat={chat} thread={thread} focus={focus} setMode={setMode} jumpRef={threadRef} />
        ) : error ? (
          <div className="body">
            <ErrorNote error={error} retry={() => store.open(gid).then(() => setError(null), setError)} />
          </div>
        ) : (
          <div className="body">
            <Loading label="Loading messages" />
          </div>
        )}
      </div>
      <Composer
        key={gid}
        chat={chat}
        mode={mode}
        clearMode={() => setMode(null)}
        onSent={() => dispatchEvent(new Event("chat:bottom"))}
        onHangout={() => setStarting(true)}
      />
      <StartHangout open={starting} onClose={() => setStarting(false)} gid={gid} />
    </div>
  );
}

function BackButton() {
  return (
    <button className="icon-btn mobile-only" onClick={() => go("/chats")} aria-label="Back to chats">
      <Icon name="back" />
    </button>
  );
}

function Subtitle({ chat, typing, status }) {
  const { session } = useApp();
  const who = [...(typing?.keys() ?? [])].map((u) => chat.members.find((m) => m.id === u)?.username).filter(Boolean);
  if (who.length) return <small className="typing">{chat.kind === "direct" ? "typing…" : `${names(who)} ${who.length > 1 ? "are" : "is"} typing…`}</small>;
  if (status !== "live") return <small>{status === "offline" ? "Reconnecting…" : "Connecting…"}</small>;
  if (chat.kind === "direct") return <small>{lastSeen(chat.members.find((m) => m.id === chat.peerId))}</small>;
  return <small>{chat.members.map((m) => (m.id === session.user.id ? "you" : m.username)).join(", ")}</small>;
}

// The hangout that needs attention stays in reach however long the chat gets.
function HangoutBanner({ chat, polls, onJump }) {
  const { session, spotsById } = useApp();
  const poll = [...polls.values()]
    .filter((p) => p.groupId === chat.id && (p.status === "open" || p.voting || (p.plan && p.date >= todayIso())))
    .sort((a, b) => (b.status === "open") - (a.status === "open") || Number(b.id.slice(1)) - Number(a.id.slice(1)))[0];
  if (!poll) return null;
  if (poll.status === "open") {
    const answered = poll.answeredIds.includes(session.user.id);
    return (
      <div className="hangout-banner">
        <Icon name="route" size={20} />
        <span>
          <strong>Hangout poll</strong>
          <small>
            {dayList(poll.dates)}, {poll.answeredIds.length} of {poll.answeredIds.length + poll.pendingIds.length} answered
          </small>
        </span>
        <button className={`btn small ${answered ? "ghost" : "primary"}`} onClick={() => go(answered ? `/p/${poll.id}` : `/p/${poll.id}/answer`)}>
          {answered ? "See answers" : "Answer"}
        </button>
      </div>
    );
  }
  if (poll.voting) {
    const mine = needsVote(poll, session.user.id);
    return (
      <div className="hangout-banner">
        <Icon name="route" size={20} />
        <span>
          <strong>Choose a plan</strong>
          <small>
            {Object.keys(poll.votes).length} of {poll.voterIds.length} voted
          </small>
        </span>
        <button className={`btn small ${mine ? "primary" : "ghost"}`} onClick={() => go(`/p/${poll.id}/results`)}>
          {mine ? "Vote" : "See votes"}
        </button>
      </div>
    );
  }
  const first = poll.plan.stops[0];
  return (
    <div className="hangout-banner">
      <Icon name="calendar" size={20} />
      <span>
        <strong>{spotsById.get(first.spotId)?.name ?? "Hangout"}</strong>
        <small>
          {shortDate(poll.date)} at {slotStart(first.startSlot)}
        </small>
      </span>
      <button className="btn small ghost" onClick={() => go(`/p/${poll.id}/results`)}>
        See plan
      </button>
    </div>
  );
}

function Thread({ chat, thread, focus, setMode, jumpRef }) {
  const { api, store, session, notify } = useApp();
  const me = session.user.id;
  const box = useRef();
  const stick = useRef(true);
  const anchor = useRef(null);
  const [atEnd, setAtEnd] = useState(true);
  const [flash, setFlash] = useState(null);
  const [menu, setMenu] = useState(null);
  const [forward, setForward] = useState(null);
  const [info, setInfo] = useState(null);
  const [photo, setPhoto] = useState(null);
  const [removing, setRemoving] = useState(null);
  // Where reading stopped when the chat was opened. The divider stays put after that.
  const [readTo] = useState(() => (chat.unread ? (chat.receipts[me]?.read ?? 0) : Infinity));

  const list = useMemo(() => [...thread.list, ...thread.pending], [thread.list, thread.pending]);
  const newest = thread.list.at(-1);

  const toEnd = useCallback((smooth) => {
    stick.current = true;
    box.current?.scrollTo({ top: box.current.scrollHeight, behavior: smooth ? "smooth" : "auto" });
  }, []);

  useLayoutEffect(() => {
    const el = box.current;
    if (anchor.current != null) {
      el.scrollTop = el.scrollHeight - anchor.current;
      anchor.current = null;
    } else if (stick.current) toEnd();
  }, [list, toEnd]);

  // Photos, a taller composer or the phone keyboard change the height. Stay at the end.
  useEffect(() => {
    const watch = new ResizeObserver(() => stick.current && toEnd());
    watch.observe(box.current);
    watch.observe(box.current.firstElementChild);
    const down = () => toEnd();
    addEventListener("chat:bottom", down);
    return () => {
      watch.disconnect();
      removeEventListener("chat:bottom", down);
    };
  }, [toEnd]);

  // On opening with unread messages, start at the divider instead of the end.
  useLayoutEffect(() => {
    const el = box.current.querySelector(".unread-line");
    if (el && !focus) {
      stick.current = false;
      el.scrollIntoView({ block: "center" });
      onScroll();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const unread = chat.unread;
  useEffect(() => {
    const read = () => {
      if (unread && !document.hidden && atEnd) api.read(chat.id, newest?.id ?? null).catch(() => {});
    };
    read();
    document.addEventListener("visibilitychange", read);
    return () => document.removeEventListener("visibilitychange", read);
  }, [api, chat.id, unread, atEnd, newest?.id]);

  const older = useCallback(async () => {
    const el = box.current;
    if (!el) return;
    anchor.current = el.scrollHeight - el.scrollTop;
    stick.current = false;
    try {
      if (!(await store.loadOlder(chat.id))) anchor.current = null;
    } catch (e) {
      anchor.current = null;
      notify(explain(e));
    }
  }, [store, chat.id, notify]);

  function onScroll() {
    const el = box.current;
    const end = el.scrollHeight - el.scrollTop - el.clientHeight < 60;
    stick.current = end;
    setAtEnd(end);
    if (el.scrollTop < 160 && thread.older && !thread.busy && anchor.current == null) older();
  }

  const jump = useCallback(
    async (id) => {
      stick.current = false;
      try {
        if (!(await store.reach(chat.id, id))) return notify("That message isn't here any more.");
      } catch (e) {
        return notify(explain(e));
      }
      requestAnimationFrame(() => {
        anchor.current = null;
        stick.current = false;
        document.getElementById(id)?.scrollIntoView({ block: "center" });
        setFlash(id);
        setTimeout(() => setFlash(null), 1600);
      });
    },
    [store, chat.id, notify],
  );
  jumpRef.current = jump;
  useEffect(() => {
    if (focus) jump(focus);
  }, [focus, jump]);

  const run = useCallback(
    async (fn) => {
      try {
        const m = await fn();
        if (m?.id) store.upsert(m);
      } catch (e) {
        notify(explain(e));
      }
    },
    [store, notify],
  );
  const actions = useMemo(
    () => ({
      menu: (message, at) => setMenu({ message, at }),
      reply: (message) => setMode({ type: "reply", message }),
      jump,
      photo: setPhoto,
      info: setInfo,
      retry: (m) => store.retry(m.groupId, m.clientId),
      discard: (m) => store.discard(m.groupId, m.clientId),
    }),
    [jump, setMode, store],
  );

  // A poll has one card for the vote and one for the result, and more if it is reopened.
  // Only the newest is shown in full.
  const plans = new Map(list.filter((m) => m.kind === "plan").map((m) => [m.pollId, m.id]));

  async function forwardTo(message, chats) {
    setForward(null);
    try {
      for (const id of chats) await api.send(id, { forwardOf: message.id });
      notify(chats.length > 1 ? `Forwarded to ${chats.length} chats` : "Forwarded");
      if (chats.length === 1) go(`/g/${chats[0]}`);
    } catch (e) {
      notify(explain(e));
    }
  }

  return (
    <>
      <div className="thread" ref={box} onScroll={onScroll} role="log" aria-label="Messages">
        <div>
          {thread.older && (
            <button className="btn ghost small older" onClick={older} disabled={thread.busy}>
              {thread.busy ? "Loading…" : "Load older messages"}
            </button>
          )}
          {list.length === 0 && (
            <div className="thread-empty">
              <h2>{chat.kind === "direct" ? `Say hello to ${chat.name}` : "No messages yet"}</h2>
              <p>Send a message, or tap Plan to find a time and a place that suit everyone.</p>
            </div>
          )}
          <ol className="messages">
            {list.map((m, i) => {
              const prev = list[i - 1];
              const newDay = !prev || daysAgo(prev.sentAt) !== daysAgo(m.sentAt);
              const firstNew = m.seq > readTo && !(prev?.seq > readTo);
              const head =
                newDay || firstNew || prev.senderId !== m.senderId || prev.kind === "system" || new Date(m.sentAt) - new Date(prev.sentAt) > 6e5;
              return [
                newDay && (
                  <li key={`d${m.id}`} className="notice day">
                    <span>{dayName(m.sentAt)}</span>
                  </li>
                ),
                firstNew && (
                  <li key="unread" className="unread-line">
                    <span>New messages</span>
                  </li>
                ),
                <Message
                  key={m.clientId ?? m.id}
                  m={m}
                  chat={chat}
                  me={me}
                  head={head}
                  flash={flash === m.id}
                  later={(m.kind === "hangout" && plans.has(m.pollId)) || (m.kind === "plan" && plans.get(m.pollId) !== m.id)}
                  actions={actions}
                />,
              ];
            })}
          </ol>
        </div>
      </div>
      {!atEnd && (
        <button className="to-end" onClick={() => toEnd(true)} aria-label={unread ? `${unread} new messages. Go to the latest` : "Go to the latest message"}>
          {unread > 0 && <b className="count">{unread}</b>}
          <Icon name="down" />
        </button>
      )}

      <MessageMenu
        menu={menu}
        chat={chat}
        me={me}
        onClose={() => setMenu(null)}
        run={run}
        onReply={actions.reply}
        onEdit={(message) => setMode({ type: "edit", message })}
        onForward={setForward}
        onInfo={setInfo}
        onDelete={setRemoving}
      />
      <ForwardSheet message={forward} onClose={() => setForward(null)} onForward={forwardTo} />
      <InfoSheet message={info && (thread.list.find((m) => m.id === info.id) ?? null)} chat={chat} me={me} onClose={() => setInfo(null)} run={run} />
      <DeleteSheet message={removing} chat={chat} me={me} onClose={() => setRemoving(null)} run={run} />
      {photo && <PhotoViewer m={photo} onClose={() => setPhoto(null)} />}
    </>
  );
}

function MessageMenu({ menu, chat, me, onClose, run, onReply, onEdit, onForward, onInfo, onDelete }) {
  const { api, notify } = useApp();
  const [more, setMore] = useState(false);
  useEffect(() => setMore(false), [menu]);
  const m = menu?.message;
  const act = (fn) => () => {
    onClose();
    fn(m);
  };
  const react = (emoji) => {
    onClose();
    run(() => api.react(chat.id, m.id, m.reactions[me] === emoji ? null : emoji));
  };
  const mine = m?.senderId === me;
  const card = m && ["hangout", "plan"].includes(m.kind);
  async function copy() {
    try {
      await navigator.clipboard.writeText(m.text);
    } catch {
      // Phones on the laptop's address have no clipboard API, so use the older way.
      const el = Object.assign(document.createElement("textarea"), { value: m.text });
      document.body.append(el);
      el.select();
      document.execCommand("copy");
      el.remove();
    }
    notify("Copied");
  }
  return (
    <Popover at={menu && (more ? { ...menu.at } : menu.at)} onClose={onClose} label="Message options">
      {m &&
        (more ? (
          <EmojiGrid onPick={react} />
        ) : (
          <>
            <div className="quick-react">
              {QUICK.map((e) => (
                <button key={e} className={m.reactions[me] === e ? "on" : ""} aria-label={`React with ${e}`} onClick={() => react(e)}>
                  {e}
                </button>
              ))}
              <button aria-label="More emoji" onClick={() => setMore(true)}>
                <Icon name="plus" size={20} />
              </button>
            </div>
            <MenuItem icon="reply" onClick={act(onReply)}>
              Reply
            </MenuItem>
            {m.text && (
              <MenuItem icon="copy" onClick={act(copy)}>
                Copy text
              </MenuItem>
            )}
            {!card && m.kind !== "poll" && (
              <MenuItem icon="forward" onClick={act(onForward)}>
                Forward
              </MenuItem>
            )}
            {mine && !m.forwarded && ["text", "image", "file"].includes(m.kind) && (
              <MenuItem icon="edit" onClick={act(onEdit)}>
                Edit
              </MenuItem>
            )}
            <MenuItem icon="star" onClick={act(() => run(() => api.star(chat.id, m.id, !m.starred)))}>
              {m.starred ? "Remove star" : "Star"}
            </MenuItem>
            {(mine || Object.keys(m.reactions).length > 0) && (
              <MenuItem icon="info" onClick={act(onInfo)}>
                Info
              </MenuItem>
            )}
            <MenuItem icon="trash" danger onClick={act(onDelete)}>
              Delete
            </MenuItem>
          </>
        ))}
    </Popover>
  );
}

function DeleteSheet({ message, chat, me, onClose, run }) {
  const { api } = useApp();
  const card = message && ["hangout", "plan"].includes(message.kind);
  const all = message && !card && (message.senderId === me || (chat.kind === "group" && chat.adminIds.includes(me)));
  const remove = (everyone) => () => {
    onClose();
    run(() => api.deleteMessage(chat.id, message.id, everyone));
  };
  return (
    <Sheet open={Boolean(message)} onClose={onClose} title="Delete message?">
      <div className="sheet-form">
        {all && (
          <button className="btn danger wide" onClick={remove(true)}>
            Delete for everyone
          </button>
        )}
        <button className="btn ghost wide" onClick={remove(false)}>
          Delete for me
        </button>
      </div>
    </Sheet>
  );
}

function InfoSheet({ message, chat, me, onClose, run }) {
  const { api } = useApp();
  const last = useRef(message);
  if (message) last.current = message;
  const m = last.current;
  if (!m) return null;
  const person = (id) => chat.members.find((x) => x.id === id);
  const { read, delivered, who } = progress(chat, m, me);
  const groups = [
    ["Read", read],
    ["Delivered", delivered.filter((u) => !read.includes(u))],
    ["Not delivered yet", who.filter((u) => !delivered.includes(u))],
  ];
  const Row = ({ id, end }) => (
    <li>
      <Avatar id={id} name={person(id)?.username ?? "?"} photoId={person(id)?.photoId} size={36} colour={lineColour(id, chat.memberIds)} />
      <span>{id === me ? "You" : (person(id)?.username ?? "Someone who left")}</span>
      {end}
    </li>
  );
  return (
    <Sheet open={Boolean(message)} onClose={onClose} title="Message info">
      <div className="sheet-form info-sheet">
        {Object.keys(m.reactions).length > 0 && (
          <section>
            <h3>Reactions</h3>
            <ul>
              {Object.entries(m.reactions).map(([u, e]) => (
                <Row
                  key={u}
                  id={u}
                  end={
                    <>
                      {u === me && (
                        <button className="link" onClick={() => run(() => api.react(chat.id, m.id, null))}>
                          Remove
                        </button>
                      )}
                      <b className="emoji">{e}</b>
                    </>
                  }
                />
              ))}
            </ul>
          </section>
        )}
        {m.senderId === me &&
          groups.map(
            ([label, ids]) =>
              ids.length > 0 && (
                <section key={label}>
                  <h3>{label}</h3>
                  <ul>
                    {ids.map((u) => (
                      <Row key={u} id={u} />
                    ))}
                  </ul>
                </section>
              ),
          )}
        {m.senderId === me && !who.length && <p className="muted">No one else was in the chat when you sent this.</p>}
      </div>
    </Sheet>
  );
}

export function PhotoViewer({ m, onClose }) {
  const { session } = useApp();
  const { url } = useMedia(m.media?.id);
  const src = m.localUrl ?? url;
  useEffect(() => {
    const key = (e) => e.key === "Escape" && onClose();
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, [onClose]);
  return (
    <div className="viewer" role="dialog" aria-modal="true" aria-label="Photo" onClick={onClose}>
      <header onClick={(e) => e.stopPropagation()}>
        <button className="icon-btn" onClick={onClose} aria-label="Close" autoFocus>
          <Icon name="close" />
        </button>
        <span className="grow">{m.senderId === session.user.id ? "You" : m.senderName}</span>
        <button className="icon-btn" onClick={() => save(src, m.media?.name || "Photo.jpg")} aria-label="Save photo">
          <Icon name="download" />
        </button>
      </header>
      {src && <img src={src} alt={m.text || "Photo"} />}
      {m.text && <p>{m.text}</p>}
    </div>
  );
}
