import { useState } from "react";
import { useApp } from "../lib/app.js";
import { useChats } from "../lib/store.js";
import { explain } from "../lib/errors.js";
import { go } from "../lib/router.js";
import { dayList, lineColour, longDate, names, shortDate, span } from "../lib/format.js";
import { Icon } from "./Icon.jsx";
import { needsVote } from "./PlanVote.jsx";

// Everyone's line running into one stop. A line fills in when that friend answers, and
// the stop is ticked once there is a plan.
export function Converge({ ids, all, done, arrived }) {
  const shown = ids.slice(0, 8);
  const gap = 56 / (shown.length + 1);
  return (
    <svg className="converge" viewBox="0 0 240 56" aria-hidden="true">
      {shown.map((id, i) => {
        const y = gap * (i + 1);
        return (
          <path
            key={id}
            d={`M-4 ${y} H88 C138 ${y} 138 28 186 28 H216`}
            style={{ stroke: lineColour(id, all) }}
            className={done.includes(id) ? "in" : ""}
          />
        );
      })}
      <circle cx="218" cy="28" r="11" className={arrived ? "stop arrived" : "stop"} />
      {arrived && <path d="M213 28.5l3.5 3.5 6.5-7" className="mark" />}
    </svg>
  );
}

export function HangoutCard({ pollId, chat, later }) {
  const { session, store } = useApp();
  const { polls } = useChats(store);
  const me = session.user.id;
  const poll = polls.get(pollId);
  const nameOf = (id) => (id === me ? "you" : (chat.members.find((m) => m.id === id)?.username ?? "someone who left"));

  if (!poll)
    return (
      <div className="hangout">
        <strong>Hangout poll</strong>
        <p>This was planned before you joined.</p>
      </div>
    );
  const people = [...poll.answeredIds, ...poll.pendingIds].sort((a, b) => chat.memberIds.indexOf(a) - chat.memberIds.indexOf(b));

  if (poll.status === "cancelled")
    return (
      <div className="hangout off">
        <strong>Hangout poll cancelled</strong>
        <p>{dayList(poll.dates)}</p>
      </div>
    );
  if (poll.status === "closed")
    return (
      <div className="hangout off">
        <strong>Hangout poll closed</strong>
        <p>{poll.answeredIds.length === 1 ? "1 person" : `${poll.answeredIds.length} people`} answered.</p>
        {!later && (
          <button className="btn ghost small" onClick={() => go(`/p/${poll.id}/results`)}>
            See the result
          </button>
        )}
      </div>
    );
  const answered = poll.answeredIds.includes(me);
  return (
    <div className="hangout">
      <Converge ids={people} all={chat.memberIds} done={poll.answeredIds} />
      <strong>Hangout poll</strong>
      <p>{dayList(poll.dates)}</p>
      <p className="muted">
        {poll.pendingIds.length
          ? `${poll.answeredIds.length} of ${people.length} answered. Waiting for ${names(poll.pendingIds.map(nameOf))}.`
          : "Everyone has answered."}
      </p>
      <button
        className={`btn small ${answered && poll.pendingIds.length ? "ghost" : "primary"}`}
        onClick={() => go(answered ? `/p/${poll.id}` : `/p/${poll.id}/answer`)}
      >
        {!answered ? "Answer" : poll.pendingIds.length || poll.createdBy !== me ? "See answers" : "Make the plan"}
      </button>
    </div>
  );
}

const CHOICES = [
  ["going", "Going"],
  ["maybe", "Maybe"],
  ["no", "Can't go"],
];

export function PlanCard({ pollId, chat, later }) {
  const { session, store, spotsById } = useApp();
  const { polls } = useChats(store);
  const poll = polls.get(pollId);
  if (!poll) return <HangoutCard pollId={pollId} chat={chat} />;
  const me = session.user.id;
  if (later || poll.status === "open")
    return (
      <div className="hangout off">
        <strong>Earlier plan</strong>
        <p>{later ? "There's a newer update further down." : "The poll is open again, so answers can change."}</p>
        {!later && (
          <button className="btn ghost small" onClick={() => go(`/p/${poll.id}/answer`)}>
            {poll.answeredIds.includes(me) ? "Change my answer" : "Answer"}
          </button>
        )}
      </div>
    );
  if (poll.voting) {
    const count = Object.keys(poll.votes).length;
    return (
      <div className="hangout">
        <strong>{poll.options.length} plans to choose from</strong>
        <ol className="mini-stops">
          {poll.options.map((o, i) => (
            <li key={i}>
              <time>{Object.values(poll.votes).filter((v) => v === i).length}</time>
              <span>
                {spotsById.get(o.spotId)?.name ?? `Spot ${o.spotId}`}, {shortDate(o.date)} {span(...o.window)}
              </span>
            </li>
          ))}
        </ol>
        <p className="muted">
          {count} of {poll.voterIds.length} voted.
        </p>
        <button className={`btn small ${needsVote(poll, me) ? "primary" : "ghost"}`} onClick={() => go(`/p/${poll.id}/results`)}>
          {needsVote(poll, me) ? "Vote" : "See votes"}
        </button>
      </div>
    );
  }
  const out = poll.leftOutIds ?? [];
  if (!poll.plan)
    return (
      <div className="hangout">
        <strong>{poll.commonSlots.length ? "No place fits enough of you" : "No time works for enough of you"}</strong>
        <p>See what got in the way. The organiser can reopen the poll so answers can change.</p>
        <button className="btn ghost small" onClick={() => go(`/p/${poll.id}/results`)}>
          See why
        </button>
      </div>
    );
  const { stops, window: when } = poll.plan;
  const people = [...new Set([...poll.answeredIds, ...poll.skippedIds])];
  return (
    <div className="hangout plan">
      <Converge ids={people} all={chat.memberIds} done={poll.answeredIds.filter((u) => !out.includes(u) && poll.rsvps[u] !== "no")} arrived />
      <strong>{spotsById.get(stops[0]?.spotId)?.name ?? "The plan"}</strong>
      <p>
        {longDate(poll.date)}, {span(...when)}
      </p>
      {out.length > 0 && (
        <p className="muted">
          Works for {poll.answeredIds.length - out.length} of {poll.answeredIds.length}. No plan fits everyone.
        </p>
      )}
      <ol className="mini-stops">
        {stops.map((s) => (
          <li key={s.spotId}>
            <time>{span(s.startSlot, s.endSlot).split("–")[0]}</time>
            <span>{spotsById.get(s.spotId)?.name ?? `Spot ${s.spotId}`}</span>
          </li>
        ))}
      </ol>
      <Rsvp poll={poll} me={me} chat={chat} />
      <button className="btn ghost small" onClick={() => go(`/p/${poll.id}/results`)}>
        <Icon name="map" size={18} /> Places and routes
      </button>
    </div>
  );
}

export function Rsvp({ poll, me, chat }) {
  const { api, store, notify } = useApp();
  const [busy, setBusy] = useState(false);
  const mine = poll.rsvps[me];
  async function choose(status) {
    if (status === mine || busy) return;
    setBusy(true);
    try {
      store.setPoll(await api.rsvp(poll.id, status));
    } catch (e) {
      notify(explain(e));
    } finally {
      setBusy(false);
    }
  }
  const nameOf = (id) => (id === me ? "you" : chat.members.find((m) => m.id === id)?.username);
  const going = Object.keys(poll.rsvps).filter((u) => poll.rsvps[u] === "going").map(nameOf).filter(Boolean);
  return (
    <div className="rsvp">
      <div className="rsvp-row" role="group" aria-label="Are you going?">
        {CHOICES.map(([key, label]) => (
          <button key={key} aria-pressed={mine === key} className={mine === key ? "on" : ""} onClick={() => choose(key)}>
            {label}
          </button>
        ))}
      </div>
      <p className="muted">{going.length ? `Going: ${names(going)}` : "No one has said they're going yet."}</p>
    </div>
  );
}
