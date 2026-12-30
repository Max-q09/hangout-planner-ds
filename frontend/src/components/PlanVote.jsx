import { useState } from "react";
import { useApp } from "../lib/app.js";
import { explain } from "../lib/errors.js";
import { names, rupees, shortDate, slotStart, span } from "../lib/format.js";
import { ErrorNote } from "./States.jsx";

export const needsVote = (poll, me) => Boolean(poll.voting && poll.voterIds.includes(me) && poll.votes[me] === undefined);

// The plans side by side, with one vote each. The server ends the vote once the outcome is
// clear, and the organiser can end it sooner.
export function PlanVote({ poll, me, nameOf }) {
  const { api, store, notify, spotsById } = useApp();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const label = (id) => (id === me ? "You" : nameOf(id));
  const place = (id) => spotsById.get(id)?.name ?? `Spot ${id}`;
  const backers = poll.options.map((_, i) => Object.keys(poll.votes).filter((u) => poll.votes[u] === i));
  const most = Math.max(...backers.map((b) => b.length));
  const leading = backers.flatMap((b, i) => (most > 0 && b.length === most ? [i] : []));
  const count = Object.keys(poll.votes).length;
  const organiser = poll.editorId === me;
  const canVote = poll.voterIds.includes(me);

  async function run(change) {
    setBusy(true);
    setError(null);
    try {
      const next = await change();
      store.setPoll(next);
      if (!next.voting) notify("The plan is set");
    } catch (e) {
      setError(e);
      notify(explain(e));
    } finally {
      setBusy(false);
    }
  }
  const finish = (option) => run(() => api.finalize(poll.id, option));

  return (
    <>
      <p className="muted">
        Vote for the plan you like best. It's final once more than half of you pick the same one, or when everyone has voted
        and one plan leads. You can change your vote until then.
      </p>
      <ol className="recs options">
        {poll.options.map((o, i) => {
          const mine = poll.votes[me] === i;
          const trips = Object.values(o.trips);
          const longest = Math.max(...trips.map((t) => t.minutes));
          const fare = Math.max(...trips.map((t) => t.costRs));
          return (
            <li key={i} className={`option ${mine ? "on" : ""}`}>
              <h3>{place(o.spotId)}</h3>
              <p>
                {shortDate(o.date)}, {span(...o.window)}
              </p>
              {o.stops.length > 0 && (
                <ol className="mini-stops">
                  {o.stops.map((s) => (
                    <li key={s.spotId}>
                      <time>{slotStart(s.startSlot)}</time>
                      <span>{place(s.spotId)}</span>
                    </li>
                  ))}
                </ol>
              )}
              <p className="muted">
                {o.leftOutIds.length
                  ? `Works for ${trips.length} of ${poll.answeredIds.length}. Doesn't suit ${names(o.leftOutIds.map(label).map((n) => (n === "You" ? "you" : n)))}.`
                  : "Works for everyone who answered."}{" "}
                Longest trip {longest} min, {fare ? `fares up to ${rupees(fare)}` : "no fares"}.
              </p>
              <div className="option-foot">
                <span>
                  <b>{backers[i].length === 1 ? "1 vote" : `${backers[i].length} votes`}</b>
                  {backers[i].length > 0 && <small>{names(backers[i].map(label))}</small>}
                </span>
                {canVote && (
                  <button
                    className={`btn small ${mine ? "primary" : "ghost"}`}
                    aria-pressed={mine}
                    disabled={busy}
                    onClick={() => run(() => api.votePlan(poll.id, mine ? null : i))}
                  >
                    {mine ? "Voted" : "Vote"}
                  </button>
                )}
              </div>
              {organiser && leading.length > 1 && leading.includes(i) && (
                <button className="link" disabled={busy} onClick={() => finish(i)}>
                  Break the tie with this plan
                </button>
              )}
            </li>
          );
        })}
      </ol>
      <p className="tally">
        <strong>{count}</strong> of {poll.voterIds.length} voted
      </p>
      <ErrorNote error={error} compact />
      {organiser && leading.length === 1 && (
        <button className="btn primary wide" disabled={busy} onClick={() => finish(leading[0])}>
          Finish now with {place(poll.options[leading[0]].spotId)}
        </button>
      )}
    </>
  );
}
