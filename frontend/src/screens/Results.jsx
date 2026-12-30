import { useState } from "react";
import { useApp } from "../lib/app.js";
import { useChats } from "../lib/store.js";
import { go } from "../lib/router.js";
import { useLoad } from "../lib/useLoad.js";
import { hours, lineColour, longDate, names, rupees, span, TAG_LABEL } from "../lib/format.js";
import { Screen } from "../components/Screen.jsx";
import { Rsvp } from "../components/HangoutCard.jsx";
import { PlanVote } from "../components/PlanVote.jsx";
import { Empty, Gate } from "../components/States.jsx";
import { Icon } from "../components/Icon.jsx";
import { Sheet } from "../components/Sheet.jsx";
import { explain } from "../lib/errors.js";

export function usePlan(pid) {
  const { api, store } = useApp();
  const live = useChats(store).polls.get(pid);
  return useLoad(async () => {
    const poll = await api.status(pid);
    if (poll.status === "open") {
      // The organiser reopened it, so there's no plan to show until it closes again.
      go(`/p/${pid}`, { replace: true });
      return new Promise(() => {});
    }
    const [group, results] = await Promise.all([api.group(poll.groupId), api.results(pid)]);
    // The plan the group voted for comes first, then the other places by score.
    const picked = poll.options?.[poll.chosen]?.spotId;
    results.recommendations = [...results.recommendations]
      .sort((a, b) => (b.spotId === picked) - (a.spotId === picked))
      .map((r, i) => ({ ...r, rank: i + 1 }));
    const ids = [...new Set([...group.memberIds, ...poll.answeredIds])];
    const nameOf = (id) => group.members.find((m) => m.id === id)?.username ?? "Former member";
    return { poll, group, results, ids, nameOf };
  }, [api, pid, live?.status, live?.chosen, live?.voting]);
}

const REASONS = {
  no_tag_match: "No spot matches the activities anyone picked.",
  no_spot_in_budget: (d) => `No spot fits the group's lowest budget of ${rupees(d.minBudget)} per person.`,
  no_spot_open: "No matching spot is open for the whole free window.",
  no_common_window: "There's no window that everyone shares.",
};

export default function Results({ pid }) {
  const plan = usePlan(pid);
  const gid = plan.data?.poll.groupId;
  const voting = plan.data?.poll.voting;
  const recs = voting ? [] : (plan.data?.results.recommendations ?? []);
  return (
    <Screen
      back={gid ? `/g/${gid}` : "/chats"}
      title={voting ? "Choose a plan" : "The plan"}
      sub={plan.data?.group.name}
      dock={
        recs.length > 0 && (
          <div className="row">
            <button className="btn ghost grow" onClick={() => go(`/p/${pid}/map`)}>
              <Icon name="map" size={20} /> Routes
            </button>
            <button className="btn primary grow" onClick={() => go(`/p/${pid}/plan`)}>
              <Icon name="list" size={20} /> Itinerary
            </button>
          </div>
        )
      }
    >
      <Gate load={plan} label="Finding spots">
        {(d) => <Body {...d} pid={pid} />}
      </Gate>
    </Screen>
  );
}

function Body({ poll, group, results, ids, nameOf, pid }) {
  const { session, store } = useApp();
  const live = useChats(store).polls.get(pid) ?? poll;
  const me = session.user.id;
  const { commonSlots, fallback, recommendations: recs, diagnostics } = results;
  const out = poll.leftOutIds ?? [];
  // Plans saved by an earlier version have no planWindow. They use the first shared run.
  const when =
    poll.planWindow ??
    (commonSlots.length && [
      commonSlots[0][0],
      poll.durationSlots ? Math.min(commonSlots[0][1], commonSlots[0][0] + poll.durationSlots) : commonSlots[0][1],
    ]);
  const also = commonSlots.filter(([a, b]) => !(a <= when[0] && when[1] <= b));
  const label = (id) => (id === me ? "You" : nameOf(id));
  const picked = poll.options?.[poll.chosen]?.spotId;
  const skipped = live.skippedIds.length > 0 && (
    <p className="note">Planned without {names(live.skippedIds.map(label).map((n) => (n === "You" ? "you" : n)))}, who hadn't answered.</p>
  );
  // The live poll can finish its vote a moment before this page has reloaded.
  if (poll.voting)
    return (
      <>
        {skipped}
        <PlanVote poll={live.voting ? live : poll} me={me} nameOf={nameOf} />
        <Reopen poll={poll} me={me} nameOf={nameOf} />
      </>
    );

  return (
    <>
      <section className="window">
        {commonSlots.length ? (
          <>
            <p>
              {out.length
                ? `Works for ${poll.answeredIds.length - out.length} of ${poll.answeredIds.length} on ${longDate(poll.date)}`
                : `Everyone's free on ${longDate(poll.date)}`}
            </p>
            <h2>{span(...when)}</h2>
            {poll.durationSlots && <p className="muted">Planned for {hours(poll.durationSlots)}, the shortest length anyone asked for.</p>}
            {also.length > 0 && <p className="muted">Also free {also.map((w) => span(...w)).join(", ")}</p>}
          </>
        ) : (
          <>
            <p>{longDate(poll.date)}</p>
            <h2 className="none">No stretch of {hours(poll.durationSlots ?? 4)} works for everyone</h2>
            {fallback ? (
              <p className="muted">
                The best half-hour is {span(fallback.startSlot, fallback.endSlot)}, when {fallback.availableCount} of{" "}
                {poll.answeredIds.length} are free. No plan suits more than half of the group either.
              </p>
            ) : (
              <p className="muted">Nobody marked any free time.</p>
            )}
          </>
        )}
      </section>

      {skipped}

      {out.length > 0 && (
        <p className="note">
          No plan fits everyone's answers, so this one goes with the majority. It doesn't fit the time or budget of{" "}
          {names(out.map(label).map((n) => (n === "You" ? "you" : n)))}.
        </p>
      )}

      {live.plan && (
        <section className="going">
          <Rsvp poll={live} me={me} chat={group} />
        </section>
      )}

      {diagnostics?.stub && <p className="note">These are fixed sample spots. The real planner isn't connected.</p>}

      {commonSlots.length > 0 && recs.length === 0 && (
        <Empty title="No spot fits">
          {typeof REASONS[diagnostics?.reason] === "function"
            ? REASONS[diagnostics.reason](diagnostics)
            : (REASONS[diagnostics?.reason] ?? "No spot matches everyone's answers.")}{" "}
          No plan suits more than half of the group either.
        </Empty>
      )}

      <ol className="recs">
        {recs.map((r) => {
          const trips = Object.entries(r.perUser).sort((a, b) => ids.indexOf(a[0]) - ids.indexOf(b[0]));
          const max = Math.max(...trips.map(([, t]) => t.minutes), 1);
          const fares = trips.map(([, t]) => t.costRs);
          const [low, high] = [Math.min(...fares), Math.max(...fares)];
          const spot = r.spot;
          return (
            <li key={r.spotId} className="rec" style={{ "--d": r.rank - 1 }}>
              <button className="rec-card" onClick={() => go(`/p/${pid}/map?spot=${r.spotId}`)}>
                <span className="rank" aria-label={`Rank ${r.rank}`}>
                  {r.rank}
                </span>
                <span className="rec-head">
                  <strong>
                    {spot?.name ?? `Spot ${r.spotId}`} {r.spotId === picked && poll.options.length > 1 && <em className="tag">Voted for</em>}
                  </strong>
                  <span>
                    {(spot?.tags ?? []).map((t) => TAG_LABEL[t]).join(", ")}
                    {spot?.area ? ` in ${spot.area}` : ""}
                  </span>
                </span>
                <span className="price">
                  {rupees(spot?.priceLevel ?? 0)}
                  {spot?.priceLevel ? <small>per person</small> : null}
                </span>
                <span className="trips">
                  {trips.map(([uid, t]) => (
                    <span key={uid} className={`trip ${t.minutes === max ? "longest" : ""}`}>
                      <span className="trip-name">{label(uid)}</span>
                      <span className="trip-bar">
                        <i style={{ width: `${(t.minutes / max) * 100}%`, background: lineColour(uid, ids) }} />
                      </span>
                      <span className="trip-min">
                        {t.minutes} min, {rupees(t.costRs)}
                      </span>
                    </span>
                  ))}
                </span>
                <span className="rec-foot">
                  <span>{high === 0 ? "No fares" : low === high ? `${rupees(high)} fare each` : `Fares ₹${low} to ₹${high}`}</span>
                  <span>Score {r.score.toFixed(2)}</span>
                  <span>See routes</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
      <Reopen poll={poll} me={me} nameOf={nameOf} />
    </>
  );
}

// Answers are fixed once there's a plan, unless the organiser opens them up again.
function Reopen({ poll, me, nameOf }) {
  const { api, notify } = useApp();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  if (poll.editorId !== me)
    return poll.editorId ? (
      <p className="muted reopen">Want to change your answer? Ask {nameOf(poll.editorId)} to reopen the poll.</p>
    ) : null;
  async function reopen() {
    setBusy(true);
    try {
      await api.reopen(poll.id);
      go(`/p/${poll.id}`, { replace: true });
    } catch (e) {
      notify(explain(e));
      setBusy(false);
      setAsking(false);
    }
  }
  return (
    <>
      <button className="btn ghost wide reopen" onClick={() => setAsking(true)}>
        Let people change answers
      </button>
      <Sheet open={asking} onClose={() => setAsking(false)} title="Reopen the poll?">
        <div className="sheet-form">
          <p className="muted">
            Everyone can change their answer, and then you plan again. The plans, votes and replies so far are dropped.
          </p>
          <button className="btn primary wide" disabled={busy} onClick={reopen}>
            {busy ? "Reopening…" : "Reopen poll"}
          </button>
        </div>
      </Sheet>
    </>
  );
}
