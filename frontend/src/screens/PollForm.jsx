import { useEffect, useRef, useState } from "react";
import { useApp } from "../lib/app.js";
import { decodeSlots, encodeSlots, slotTime } from "../api/index.js";
import { go } from "../lib/router.js";
import { useLoad } from "../lib/useLoad.js";
import { hours, longDate, runs, shortDate, span, TAG_LABEL, TAGS } from "../lib/format.js";
import { Screen } from "../components/Screen.jsx";
import { ErrorNote, Gate } from "../components/States.jsx";

const STEPS = ["Days", "Length", "Time", "Activity", "Budget"];
// How long the hangout lasts, in half-hours. The plan needs a shared stretch this long.
const LENGTHS = [4, 6, 8, 10, 12, 16];
const PRESETS = [
  ["Morning", 18, 24],
  ["Afternoon", 24, 34],
  ["Evening", 34, 44],
];

export default function PollForm({ pid }) {
  const { api } = useApp();
  const load = useLoad(async () => {
    const poll = await api.status(pid);
    const group = await api.group(poll.groupId);
    return { poll, group };
  }, [api, pid]);

  return (
    <Gate load={load} label="Opening the poll">
      {({ poll, group }) =>
        poll.status !== "open" ? (
          <Screen back={`/g/${poll.groupId}`} title="Poll closed">
            <ErrorNote error={{ code: "poll_closed", status: 409 }} />
            <button className="btn primary wide" onClick={() => go(`/p/${pid}/results`)}>
              See plan
            </button>
          </Screen>
        ) : (
          <Form poll={poll} group={group} />
        )
      }
    </Gate>
  );
}

function Form({ poll, group }) {
  const { api, notify, session } = useApp();
  const mine = poll.myResponse;
  const [step, setStep] = useState(0);
  const [dir, setDir] = useState("forward");
  const [free, setFree] = useState(() => {
    const on = Array(48).fill(false);
    if (mine) for (const i of decodeSlots(mine.slots)) on[i] = true;
    return on;
  });
  const [days, setDays] = useState(() => new Set(mine?.days ?? poll.dates));
  const [length, setLength] = useState(mine?.durationSlots ?? 6);
  const [acts, setActs] = useState(() => new Set(mine?.activities ?? []));
  const [budget, setBudget] = useState(mine?.budgetMax ?? 500);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const creator =
    poll.createdBy === session.user.id ? "You" : group.members.find((m) => m.id === poll.createdBy)?.username;

  const move = (to) => {
    setDir(to > step ? "forward" : "back");
    setStep(to);
    document.querySelector(".pane .body")?.scrollTo(0, 0);
  };
  const canNext = step !== 3 || acts.size > 0;
  const many = poll.dates.length > 1;

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const slots = encodeSlots(free.flatMap((on, i) => (on ? [i] : [])));
      await api.respond(poll.id, {
        slots,
        days: poll.dates.filter((d) => days.has(d)),
        durationSlots: length,
        activities: TAGS.filter((t) => acts.has(t)),
        budgetMax: budget,
      });
      notify(mine ? "Answer updated" : "Answer sent");
      go(`/p/${poll.id}`, { replace: true });
    } catch (e) {
      setError(e);
      setBusy(false);
    }
  }

  const last = step === STEPS.length - 1;
  return (
    <Screen
      back={step === 0 ? `/g/${poll.groupId}` : undefined}
      title={mine ? "Change your answer" : "Answer the poll"}
      sub={group.name}
      dock={
        <div className="step-dock">
          <ErrorNote error={error} compact />
          <div className="row">
            {step > 0 && (
              <button className="btn ghost" onClick={() => move(step - 1)}>
                Back
              </button>
            )}
            <button
              className="btn primary grow"
              disabled={!canNext || busy}
              onClick={() => (last ? send() : move(step + 1))}
            >
              {last ? (busy ? "Sending…" : mine ? "Update answer" : "Send answer") : "Next"}
            </button>
          </div>
        </div>
      }
    >
      <ol className="steps" aria-label="Poll steps">
        {STEPS.map((s, i) => (
          <li key={s} className={i < step ? "done" : i === step ? "now" : ""} aria-current={i === step ? "step" : undefined}>
            <span>{s}</span>
          </li>
        ))}
      </ol>

      <section className={`step enter-${dir}`} key={step}>
        {step === 0 && !many && (
          <>
            <h2 className="step-title">{longDate(poll.date)}</h2>
            <p className="muted">
              {creator ? `${creator} picked this day.` : "This is the day for the hangout."} Next, say how long you want
              to hang out, when you're free, what you'd like to do and what you can spend.
            </p>
          </>
        )}
        {step === 0 && many && (
          <>
            <h2 className="step-title">Which days can you make?</h2>
            <p className="muted">
              {creator ? `${creator} offered these days.` : "These days are on offer."} The plan uses the first day that
              works for everyone, or for most of you if none does.
            </p>
            <div className="chips">
              {poll.dates.map((d) => (
                <button
                  key={d}
                  className={`chip ${days.has(d) ? "on" : ""}`}
                  aria-pressed={days.has(d)}
                  onClick={() =>
                    setDays((cur) => {
                      const n = new Set(cur);
                      n.has(d) ? n.delete(d) : n.add(d);
                      return n;
                    })
                  }
                >
                  {shortDate(d)}
                </button>
              ))}
            </div>
            {days.size === 0 && <p className="note">With no day ticked, you can't make any of them.</p>}
          </>
        )}
        {step === 1 && (
          <>
            <h2 className="step-title">How long should the hangout be?</h2>
            <p className="muted">Pick the time you'd like to spend together. The plan is as long as the shortest answer in the group.</p>
            <div className="chips">
              {LENGTHS.map((n) => (
                <button
                  key={n}
                  className={`chip ${length === n ? "on" : ""}`}
                  aria-pressed={length === n}
                  onClick={() => setLength(n)}
                >
                  {hours(n)}
                </button>
              ))}
            </div>
          </>
        )}
        {step === 2 && <FreeTime free={free} setFree={setFree} length={length} />}
        {step === 3 && (
          <>
            <h2 className="step-title">What would you like to do?</h2>
            <p className="muted">Pick at least one. Spots that match more people rank higher.</p>
            <div className="chips">
              {TAGS.map((t) => (
                <button
                  key={t}
                  className={`chip ${acts.has(t) ? "on" : ""}`}
                  aria-pressed={acts.has(t)}
                  onClick={() =>
                    setActs((s) => {
                      const n = new Set(s);
                      n.has(t) ? n.delete(t) : n.add(t);
                      return n;
                    })
                  }
                >
                  {TAG_LABEL[t]}
                </button>
              ))}
            </div>
          </>
        )}
        {step === 4 && (
          <>
            <h2 className="step-title">How much can you spend?</h2>
            <p className="muted">Per person, at one spot. Travel fares are shown separately.</p>
            <output className="budget" htmlFor="budget">
              {budget === 0 ? "Free only" : `₹${budget}`}
            </output>
            <input
              id="budget"
              type="range"
              min="0"
              max="2000"
              step="50"
              value={budget}
              onChange={(e) => setBudget(Number(e.target.value))}
              style={{ "--fill": `${(budget / 2000) * 100}%` }}
              aria-label="Budget per person in rupees"
            />
            <div className="range-ends">
              <span>₹0</span>
              <span>₹2000</span>
            </div>
            <p className="note">The lowest budget is the limit. If nothing fits everyone, the plan goes with what suits most of you.</p>
          </>
        )}
      </section>
    </Screen>
  );
}

function FreeTime({ free, setFree, length }) {
  const drag = useRef(null);
  const free0 = runs(free);

  const at = (e) => {
    const el = document.elementFromPoint(e.clientX, e.clientY);
    const v = el?.closest?.("[data-slot]")?.dataset.slot;
    return v == null ? null : Number(v);
  };
  const paint = (i, on) => setFree((cur) => (cur[i] === on ? cur : cur.map((v, j) => (j === i ? on : v))));

  function down(e) {
    const i = at(e);
    if (i == null) return;
    e.preventDefault();
    drag.current = { on: !free[i], last: i };
    paint(i, !free[i]);
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function moveP(e) {
    if (!drag.current) return;
    const i = at(e);
    if (i == null || i === drag.current.last) return;
    // Fill any cells skipped by a fast swipe.
    const [a, b] = [Math.min(i, drag.current.last), Math.max(i, drag.current.last)];
    const on = drag.current.on;
    setFree((cur) => cur.map((v, j) => (j >= a && j <= b ? on : v)));
    drag.current.last = i;
  }
  const up = () => (drag.current = null);

  useEffect(() => () => (drag.current = null), []);

  return (
    <>
      <h2 className="step-title">When are you free?</h2>
      <p className="muted">
        Tap or drag across the half-hours you could meet. The plan needs {hours(length)} in a row that everyone shares.
      </p>
      <div className="chips small">
        {PRESETS.map(([label, a, b]) => (
          <button key={label} className="chip" onClick={() => setFree((cur) => cur.map((v, i) => v || (i >= a && i < b)))}>
            + {label}
          </button>
        ))}
        <button className="chip quiet" onClick={() => setFree(Array(48).fill(false))}>
          Clear
        </button>
      </div>
      <div className="slot-grid" onPointerDown={down} onPointerMove={moveP} onPointerUp={up} onPointerCancel={up}>
        {Array.from({ length: 12 }, (_, row) => (
          <div className="slot-row" key={row}>
            <span className="slot-label">{slotTime(row * 4)}</span>
            {[0, 1, 2, 3].map((k) => {
              const i = row * 4 + k;
              return (
                <button
                  key={i}
                  data-slot={i}
                  className={`slot ${free[i] ? "on" : ""} ${free[i] && !free[i - 1] ? "start" : ""} ${free[i] && !free[i + 1] ? "end" : ""}`}
                  aria-pressed={free[i]}
                  aria-label={`${span(i, i + 1)}`}
                  onClick={(e) => e.detail === 0 && paint(i, !free[i])}
                />
              );
            })}
          </div>
        ))}
      </div>
      <p className="free-summary" aria-live="polite">
        {free0.length ? `Free ${free0.map(([a, b]) => span(a, b)).join(", ")}` : "No free time marked yet. Sending with none means you can't make it."}
      </p>
      {free0.length > 0 && !free0.some(([a, b]) => b - a >= length) && (
        <p className="note">
          Your longest stretch is shorter than {hours(length)}, so this plan can't work unless you free up more time or
          pick a shorter length.
        </p>
      )}
    </>
  );
}
