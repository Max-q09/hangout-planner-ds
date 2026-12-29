import { memo, useRef, useState } from "react";
import { useApp } from "../lib/app.js";
import { useMedia, save } from "../lib/media.js";
import { explain } from "../lib/errors.js";
import { clock, fileSize, lineColour, minutes, preview, progress, rupees, span, TAG_LABEL } from "../lib/format.js";
import { Icon } from "./Icon.jsx";
import { usePress } from "./Popover.jsx";
import { RichText, onlyEmoji } from "./RichText.jsx";
import { HangoutCard, PlanCard } from "./HangoutCard.jsx";
import { SpotMap } from "./SpotMap.jsx";

export function Ticks({ chat, message, me }) {
  if (message.state === "sending") return <span className="ticks" title="Sending"><Icon name="clock" size={14} /></span>;
  if (message.state === "failed") return <span className="ticks failed" title="Not sent"><Icon name="alert" size={15} /></span>;
  const { state } = progress(chat, message, me);
  const label = { sent: "Sent", delivered: "Delivered", read: "Read" }[state];
  return (
    <span className={`ticks ${state}`} role="img" aria-label={label} title={label}>
      <Icon name={state === "sent" ? "tick" : "ticks"} size={16} />
    </span>
  );
}

export const Message = memo(function Message({ m, chat, me, head, flash, later, actions }) {
  const { spotsById } = useApp();
  const mine = m.senderId === me;
  const press = usePress((at) => !m.state && !m.deleted && actions.menu(m, at));
  const swipe = useRef(null);
  const [dx, setDx] = useState(0);

  if (m.kind === "system")
    return (
      <li className="notice" id={m.id}>
        <span>{m.text}</span>
      </li>
    );

  const canReply = !m.state && !m.deleted;
  const swiping = {
    onTouchStart: (e) => canReply && (swipe.current = { x: e.touches[0].clientX, y: e.touches[0].clientY, axis: null }),
    onTouchMove: (e) => {
      const s = swipe.current;
      if (!s) return;
      const x = e.touches[0].clientX - s.x;
      const y = e.touches[0].clientY - s.y;
      if (!s.axis && Math.hypot(x, y) > 10) s.axis = x > Math.abs(y) * 1.5 ? "x" : "y";
      if (s.axis === "x") setDx(Math.max(0, Math.min(72, x)));
    },
    onTouchEnd: () => {
      if (swipe.current?.axis === "x" && dx > 48) actions.reply(m);
      swipe.current = null;
      setDx(0);
    },
    onTouchCancel: () => {
      swipe.current = null;
      setDx(0);
    },
  };

  const card = ["hangout", "plan"].includes(m.kind);
  const big = m.kind === "text" && !m.deleted && !m.replyTo && onlyEmoji(m.text);
  const colour = lineColour(m.senderId, chat.memberIds);
  const tally = {};
  for (const e of Object.values(m.reactions)) tally[e] = (tally[e] ?? 0) + 1;
  const reactions = Object.entries(tally);

  return (
    <li id={m.id} className={`msg ${mine ? "mine" : ""} ${head ? "head" : ""} ${flash ? "flash" : ""} ${card ? "card" : ""}`}>
      <div
        className={`bubble is-${m.kind} ${big ? "big" : ""} ${m.deleted ? "deleted" : ""}`}
        style={dx ? { transform: `translateX(${dx}px)` } : undefined}
        {...press}
        {...swiping}
        onDoubleClick={() => canReply && matchMedia("(hover: hover)").matches && actions.reply(m)}
      >
        {dx > 0 && <span className="swipe-hint" style={{ opacity: dx / 60 }}><Icon name="reply" /></span>}
        {!mine && head && chat.kind === "group" && (
          <b className="who" style={{ "--c": colour }}>
            {m.senderName}
          </b>
        )}
        {m.forwarded && !m.deleted && (
          <span className="forwarded">
            <Icon name="forward" size={14} /> Forwarded
          </span>
        )}
        {m.replyTo && !m.deleted && (
          <button className="quote" style={{ "--c": lineColour(m.replyTo.senderId, chat.memberIds) }} onClick={() => actions.jump(m.replyTo.id)}>
            <b>{m.replyTo.senderId === me ? "You" : m.replyTo.senderName}</b>
            <span>{preview(m.replyTo, spotsById)}</span>
          </button>
        )}
        {m.deleted ? (
          <p>Message deleted</p>
        ) : (
          <>
            {m.kind === "image" && <Photo m={m} onOpen={() => actions.photo(m)} />}
            {m.kind === "audio" && <Voice m={m} />}
            {m.kind === "file" && <FileCard m={m} />}
            {m.kind === "spot" && <Spot id={m.spotId} />}
            {m.kind === "poll" && <QuickVote m={m} chat={chat} me={me} />}
            {m.kind === "hangout" && <HangoutCard pollId={m.pollId} chat={chat} later={later} />}
            {m.kind === "plan" && <PlanCard pollId={m.pollId} chat={chat} later={later} />}
            {m.text && !card && (
              <p className="text">
                <RichText text={m.text} />
              </p>
            )}
          </>
        )}
        <span className="meta">
          {m.starred && <Icon name="star" size={13} />}
          {m.editedAt && <span>Edited</span>}
          <time dateTime={m.sentAt}>{clock(m.sentAt)}</time>
          {mine && !m.deleted && <Ticks chat={chat} message={m} me={me} />}
        </span>
        {!m.state && !m.deleted && (
          <button
            className="msg-more"
            aria-label="Message options"
            onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              actions.menu(m, { x: r.left, y: r.bottom + 4 });
            }}
          >
            <Icon name="down" size={18} />
          </button>
        )}
      </div>
      {reactions.length > 0 && (
        <button className="reactions" onClick={() => actions.info(m)} aria-label="See who reacted">
          {reactions.map(([emoji, n]) => (
            <span key={emoji}>
              {emoji}
              {n > 1 && ` ${n}`}
            </span>
          ))}
        </button>
      )}
      {m.state === "failed" && (
        <div className="failed-row" role="alert">
          <span>Not sent. {explain(m.error)}</span>
          <button className="link" onClick={() => actions.retry(m)}>
            Send again
          </button>
          <button className="link" onClick={() => actions.discard(m)}>
            Delete
          </button>
        </div>
      )}
    </li>
  );
});

function Photo({ m, onOpen }) {
  const { url, failed } = useMedia(m.media?.id);
  const src = m.localUrl ?? url;
  const ratio = m.media?.width && m.media?.height ? m.media.width / m.media.height : 4 / 3;
  return (
    <button className="photo" style={{ aspectRatio: Math.max(0.6, Math.min(2, ratio)) }} onClick={onOpen} disabled={!src}>
      {src ? <img src={src} alt={m.text || "Photo"} /> : <span>{failed ? "Photo unavailable" : "Loading photo"}</span>}
    </button>
  );
}

function Voice({ m }) {
  const { url } = useMedia(m.media?.id);
  const src = m.localUrl ?? url;
  const audio = useRef();
  const [on, setOn] = useState(false);
  const [at, setAt] = useState(0);
  const total = m.media?.seconds || 0;
  return (
    <div className="voice">
      <button
        className="round-btn"
        disabled={!src}
        aria-label={on ? "Pause" : "Play voice message"}
        onClick={() => {
          if (on) return audio.current.pause();
          document.querySelectorAll("audio").forEach((a) => a !== audio.current && a.pause());
          audio.current.play();
        }}
      >
        <Icon name={on ? "pause" : "play"} size={20} />
      </button>
      <span className="voice-bar">
        <i style={{ width: `${total ? Math.min(100, (at / total) * 100) : 0}%` }} />
      </span>
      <time>{minutes(on || at ? at : total)}</time>
      {src && (
        <audio
          ref={audio}
          src={src}
          preload="metadata"
          onPlay={() => setOn(true)}
          onPause={() => setOn(false)}
          onEnded={() => setAt(0)}
          onTimeUpdate={(e) => setAt(e.currentTarget.currentTime)}
        />
      )}
    </div>
  );
}

function FileCard({ m }) {
  const { url } = useMedia(m.media?.id);
  const name = m.media?.name || "File";
  return (
    <button className="file-card" disabled={!url} onClick={() => save(url, name)}>
      <Icon name="file" size={26} />
      <span>
        <strong>{name}</strong>
        <small>{m.media?.size ? fileSize(m.media.size) : ""}</small>
      </span>
      <Icon name="download" size={20} />
    </button>
  );
}

export function Spot({ id }) {
  const { spotsById, map } = useApp();
  const spot = spotsById.get(id);
  if (!spot) return <p className="text">A place</p>;
  return (
    <div className="spot-card">
      {map.data && <SpotMap map={map.data} spot={spot} />}
      <strong>{spot.name}</strong>
      <span>
        {spot.tags.map((t) => TAG_LABEL[t]).join(", ")} in {spot.area}
      </span>
      <span>
        {rupees(spot.priceLevel)}
        {spot.priceLevel ? " per person" : ""}, open {span(spot.opensAt, spot.closesAt)}
      </span>
    </div>
  );
}

function QuickVote({ m, chat, me }) {
  const { api, store, notify } = useApp();
  const mine = m.votes[me] ?? [];
  const voters = Object.keys(m.votes).length;
  async function pick(i) {
    const next = mine.includes(i) ? mine.filter((x) => x !== i) : m.question.multi ? [...mine, i] : [i];
    try {
      store.upsert(await api.vote(m.groupId, m.id, next));
    } catch (e) {
      notify(explain(e));
    }
  }
  return (
    <div className="vote">
      <strong>{m.question.text}</strong>
      <small>{m.question.multi ? "Pick one or more" : "Pick one"}</small>
      {m.question.options.map((o, i) => {
        const who = Object.keys(m.votes).filter((u) => m.votes[u].includes(i));
        const on = mine.includes(i);
        return (
          <button key={o} aria-pressed={on} className={on ? "on" : ""} disabled={Boolean(m.state)} onClick={() => pick(i)}>
            <i className="box">{on && <Icon name="check" size={14} />}</i>
            <span className="vote-text">{o}</span>
            <span className="vote-who">
              {who.slice(0, 4).map((u) => (
                <i key={u} style={{ background: lineColour(u, chat.memberIds) }} title={chat.members.find((x) => x.id === u)?.username} />
              ))}
              {who.length || ""}
            </span>
            <span className="vote-bar">
              <i style={{ width: `${voters ? (who.length / voters) * 100 : 0}%` }} />
            </span>
          </button>
        );
      })}
    </div>
  );
}
