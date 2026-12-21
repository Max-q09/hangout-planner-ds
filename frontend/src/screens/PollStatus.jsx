import { useEffect, useState } from "react";
import { useApp } from "../App.jsx";
import { decodeSlots } from "../api/index.js";
import { go } from "../lib/router.js";
import { useLoad } from "../lib/useLoad.js";
import { dayList, hours, lineColour, longDate, names, runs, rupees, shortDate, span, TAG_LABEL } from "../lib/format.js";
import { Screen } from "../components/Screen.jsx";
import { ErrorNote, Gate } from "../components/States.jsx";

export default function PollStatus({ pid }) {
  const { api } = useApp();
  // Every phone watches the poll, so all of them move to the results when it closes.
  const load = useLoad(
    async () => {
      const poll = await api.status(pid);
      const group = await api.group(poll.groupId);
      return { poll, group };
    },
    [api, pid],
    { every: 3000 },
  );
  const closed = load.data?.poll.status === "closed";
  useEffect(() => {
    if (closed) go(`/p/${pid}/results`, { replace: true });
  }, [closed, pid]);

  return (
    <Gate load={load} label="Opening the poll">
      {({ poll, group }) => <Status poll={poll} group={group} error={load.error} onClosed={load.reload} />}
    </Gate>
  );
}

function Status({ poll, group, error }) {
  const { api, session } = useApp();
  const [closing, setClosing] = useState(false);
  const [closeError, setCloseError] = useState(null);
  const me = session.user.id;
  const ids = group.memberIds;
  const nameOf = (id) => (id === me ? "You" : (group.members.find((m) => m.id === id)?.username ?? "Former member"));
  const everyone = [...poll.answeredIds, ...poll.pendingIds].sort((a, b) => ids.indexOf(a) - ids.indexOf(b));
  const waiting = poll.pendingIds.filter((id) => id !== me).map(nameOf);
  const isCreator = poll.createdBy === me;
  const ready = poll.status === "open" && poll.pendingIds.length === 0;
  const mine = poll.myResponse;
  const free = mine ? runs(Array.from({ length: 48 }, (_, i) => decodeSlots(mine.slots).includes(i))) : [];

  async function close() {
    setClosing(true);
    setCloseError(null);
    try {
      await api.close(poll.id);
      go(`/p/${poll.id}/results`, { replace: true });
    } catch (e) {
      setCloseError(e);
      setClosing(false);
    }
  }

  let dock;
  if (poll.status === "open" && isCreator) {
    dock = (
      <div className="step-dock">
        <ErrorNote error={closeError} compact />
        <button className="btn primary wide" disabled={!ready || closing} onClick={close}>
          {closing ? "Planning…" : "Close and plan"}
        </button>
        {!ready && (
          <p className="dock-hint">
            {poll.pendingIds.includes(me) ? "Answer the poll yourself first." : `Waiting for ${names(waiting)}.`}
          </p>
        )}
      </div>
    );
  } else if (poll.status === "open") {
    dock = (
      <p className="dock-hint solo">
        {nameOf(poll.createdBy)} closes the poll once everyone has answered. This page moves to the plan when they do.
      </p>
    );
  }

  return (
    <Screen back={`/g/${poll.groupId}`} title="Hangout poll" sub={group.name} dock={dock}>
      <h2 className="page-title">{poll.dates.length > 1 ? dayList(poll.dates) : longDate(poll.date)}</h2>
      <p className="tally">
        <strong>{poll.answeredIds.length}</strong> of {everyone.length} answered
      </p>
      <ul className="roster">
        {everyone.map((id) => {
          const done = poll.answeredIds.includes(id);
          return (
            <li key={id} className={done ? "done" : ""}>
              <i style={{ background: lineColour(id, ids) }} />
              <span>{nameOf(id)}</span>
              <small>{done ? "Answered" : "Waiting"}</small>
            </li>
          );
        })}
      </ul>

      {mine ? (
        <section className="my-answer">
          <h3>Your answer</h3>
          <dl>
            {poll.dates.length > 1 && (
              <>
                <dt>Days</dt>
                <dd>{mine.days?.length ? dayList(mine.days) : "None of these days"}</dd>
              </>
            )}
            {mine.durationSlots && (
              <>
                <dt>Length</dt>
                <dd>{hours(mine.durationSlots)}</dd>
              </>
            )}
            <dt>Free</dt>
            <dd>{free.length ? free.map(([a, b]) => span(a, b)).join(", ") : "Not free that day"}</dd>
            <dt>Activities</dt>
            <dd>{mine.activities.map((t) => TAG_LABEL[t]).join(", ")}</dd>
            <dt>Budget</dt>
            <dd>{mine.budgetMax === 0 ? "Free spots only" : `Up to ${rupees(mine.budgetMax)} per person`}</dd>
          </dl>
          {poll.status === "open" && (
            <button className="btn ghost small" onClick={() => go(`/p/${poll.id}/answer`)}>
              Change my answer
            </button>
          )}
        </section>
      ) : (
        poll.status === "open" && (
          <button className="btn primary wide" onClick={() => go(`/p/${poll.id}/answer`)}>
            Answer the poll
          </button>
        )
      )}
      {poll.status === "cancelled" && <p className="muted">This poll was cancelled because everyone left the group.</p>}
      <ErrorNote error={error} compact />
    </Screen>
  );
}
