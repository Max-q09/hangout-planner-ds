import { useEffect, useState } from "react";
import { useApp } from "../lib/app.js";
import { useChats } from "../lib/store.js";
import { decodeSlots } from "../api/index.js";
import { go } from "../lib/router.js";
import { useLoad } from "../lib/useLoad.js";
import { dayList, hours, lineColour, longDate, names, runs, rupees, shortDate, span, TAG_LABEL } from "../lib/format.js";
import { Screen } from "../components/Screen.jsx";
import { Converge } from "../components/HangoutCard.jsx";
import { Sheet } from "../components/Sheet.jsx";
import { ErrorNote, Gate } from "../components/States.jsx";

export default function PollStatus({ pid }) {
  const { api, store } = useApp();
  const live = useChats(store).polls.get(pid);
  // The server pushes every change to the poll, so all phones move to the plan together.
  const load = useLoad(
    async () => {
      const poll = await api.status(pid);
      const group = await api.group(poll.groupId);
      return { poll, group };
    },
    [api, pid, live],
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

  const [cancelling, setCancelling] = useState(false);
  async function cancel() {
    setCloseError(null);
    try {
      await api.cancel(poll.id);
      go(`/g/${poll.groupId}`);
    } catch (e) {
      setCloseError(e);
    } finally {
      setCancelling(false);
    }
  }
  async function close() {
    setClosing(true);
    setCloseError(null);
    try {
      await api.close(poll.id, !ready);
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
        {!ready && (
          <p className="dock-hint">
            {poll.pendingIds.includes(me)
              ? "Answer the poll yourself first."
              : `Waiting for ${names(waiting)}. If you plan now, their time and budget won't count.`}
          </p>
        )}
        <button
          className={`btn wide ${ready ? "primary" : "ghost"}`}
          disabled={closing || poll.pendingIds.includes(me)}
          onClick={close}
        >
          {closing ? "Planning…" : ready ? "Close and plan" : "Plan without waiting"}
        </button>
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
      <Converge ids={everyone} all={ids} done={poll.answeredIds} />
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
          {poll.status === "open" && <p className="muted">You can change it until the plan is made.</p>}
        </section>
      ) : (
        poll.status === "open" && (
          <button className="btn primary wide" onClick={() => go(`/p/${poll.id}/answer`)}>
            Answer the poll
          </button>
        )
      )}
      {poll.status === "cancelled" && <p className="muted">This poll was cancelled. Start a new one from the chat.</p>}
      {poll.status === "open" && (isCreator || group.adminIds?.includes(me)) && (
        <button className="link quiet" onClick={() => setCancelling(true)}>
          Cancel this poll
        </button>
      )}
      <Sheet open={cancelling} onClose={() => setCancelling(false)} title="Cancel this poll?">
        <div className="sheet-form">
          <p className="muted">Everyone's answers are dropped and the chat says it was cancelled.</p>
          <button className="btn danger wide" onClick={cancel}>
            Cancel poll
          </button>
        </div>
      </Sheet>
      <ErrorNote error={error} compact />
    </Screen>
  );
}
