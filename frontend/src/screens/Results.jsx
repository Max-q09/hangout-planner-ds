import { useApp } from "../lib/app.js";
import { useChats } from "../lib/store.js";
import { save } from "../lib/media.js";
import { invite } from "../lib/calendar.js";
import { go } from "../lib/router.js";
import { useLoad } from "../lib/useLoad.js";
import { hours, lineColour, longDate, names, rupees, span, TAG_LABEL } from "../lib/format.js";
import { Screen } from "../components/Screen.jsx";
import { Rsvp } from "../components/HangoutCard.jsx";
import { Empty, Gate } from "../components/States.jsx";
import { Icon } from "../components/Icon.jsx";

export function usePlan(pid) {
  const { api } = useApp();
  return useLoad(async () => {
    const poll = await api.status(pid);
    const [group, results] = await Promise.all([api.group(poll.groupId), api.results(pid)]);
    const ids = [...new Set([...group.memberIds, ...poll.answeredIds])];
    const nameOf = (id) => group.members.find((m) => m.id === id)?.username ?? "Former member";
    return { poll, group, results, ids, nameOf };
  }, [api, pid]);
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
  const recs = plan.data?.results.recommendations ?? [];
  return (
    <Screen
      back={gid ? `/g/${gid}` : "/chats"}
      title="The plan"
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
  const { session, store, spotsById } = useApp();
  const live = useChats(store).polls.get(pid) ?? poll;
  const calendar = () => {
    const file = new Blob([invite(live, group.name, spotsById)], { type: "text/calendar" });
    save(URL.createObjectURL(file), "hangout.ics");
  };
  const me = session.user.id;
  const { commonSlots, fallback, recommendations: recs, diagnostics } = results;
  const label = (id) => (id === me ? "You" : nameOf(id));

  return (
    <>
      <section className="window">
        {commonSlots.length ? (
          <>
            <p>Everyone's free on {longDate(poll.date)}</p>
            <h2>{span(...(poll.durationSlots ? [commonSlots[0][0], Math.min(commonSlots[0][1], commonSlots[0][0] + poll.durationSlots)] : commonSlots[0]))}</h2>
            {poll.durationSlots && <p className="muted">Planned for {hours(poll.durationSlots)}, the shortest length anyone asked for.</p>}
            {commonSlots.length > 1 && <p className="muted">Also {commonSlots.slice(1).map((w) => span(...w)).join(", ")}</p>}
          </>
        ) : (
          <>
            <p>{longDate(poll.date)}</p>
            <h2 className="none">No stretch of {hours(poll.durationSlots ?? 4)} works for everyone</h2>
            {fallback ? (
              <p className="muted">
                The best half-hour is {span(fallback.startSlot, fallback.endSlot)}, when {fallback.availableCount} of{" "}
                {poll.answeredIds.length} are free. Start a new poll in the chat with more free time marked.
              </p>
            ) : (
              <p className="muted">Nobody marked any free time. Start a new poll in the chat.</p>
            )}
          </>
        )}
      </section>

      {live.skippedIds.length > 0 && (
        <p className="note">Planned without {names(live.skippedIds.map(label).map((n) => (n === "You" ? "you" : n)))}, who hadn't answered.</p>
      )}

      {live.plan && (
        <section className="going">
          <Rsvp poll={live} me={me} chat={group} />
          <button className="btn ghost small" onClick={calendar}>
            <Icon name="calendar" size={18} /> Add to calendar
          </button>
        </section>
      )}

      {diagnostics?.stub && <p className="note">These are fixed sample spots. The real planner isn't connected.</p>}

      {commonSlots.length > 0 && recs.length === 0 && (
        <Empty title="No spot fits">
          {typeof REASONS[diagnostics?.reason] === "function"
            ? REASONS[diagnostics.reason](diagnostics)
            : (REASONS[diagnostics?.reason] ?? "No spot matches everyone's answers.")}{" "}
          Start a new poll with different activities or budgets.
        </Empty>
      )}

      <ol className="recs">
        {recs.map((r) => {
          const trips = Object.entries(r.perUser).sort((a, b) => ids.indexOf(a[0]) - ids.indexOf(b[0]));
          const max = Math.max(...trips.map(([, t]) => t.minutes), 1);
          const spot = r.spot;
          return (
            <li key={r.spotId} className="rec" style={{ "--d": r.rank - 1 }}>
              <button className="rec-card" onClick={() => go(`/p/${pid}/map?spot=${r.spotId}`)}>
                <span className="rank" aria-label={`Rank ${r.rank}`}>
                  {r.rank}
                </span>
                <span className="rec-head">
                  <strong>{spot?.name ?? `Spot ${r.spotId}`}</strong>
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
                      <span className="trip-min">{t.minutes} min</span>
                    </span>
                  ))}
                </span>
                <span className="rec-foot">
                  <span>Score {r.score.toFixed(2)}</span>
                  <span>See routes</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </>
  );
}
