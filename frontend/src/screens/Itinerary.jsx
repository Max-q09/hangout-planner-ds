import { useEffect, useRef, useState } from "react";
import { useApp } from "../App.jsx";
import { useLoad } from "../lib/useLoad.js";
import { rupees, span, TAG_LABEL } from "../lib/format.js";
import { Screen } from "../components/Screen.jsx";
import { ErrorNote, Gate } from "../components/States.jsx";
import { Icon } from "../components/Icon.jsx";
import { usePlan } from "./Results.jsx";

const REVEAL = 96;

export default function Itinerary({ pid }) {
  const plan = usePlan(pid);
  return (
    <Screen back={`/p/${pid}/results`} title="Itinerary" sub={plan.data?.group.name}>
      <Gate load={plan} label="Loading the plan">
        {(d) => <Plan pid={pid} {...d} />}
      </Gate>
    </Screen>
  );
}

function Plan({ pid, poll, nameOf }) {
  const { api, session, spotsById, notify } = useApp();
  const editor = poll.editorId === session.user.id;
  const [held, setHeld] = useState(false);
  // Others see the editor's changes within a few seconds. Pause while this phone is editing.
  const it = useLoad(() => api.itinerary(pid), [api, pid], { every: held ? 0 : 4000 });
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);

  async function edit(ops, optimistic, done) {
    setError(null);
    setSaving(true);
    if (optimistic) it.setData((cur) => ({ ...cur, stops: optimistic }));
    try {
      const next = await api.edit(pid, ops);
      it.setData(next);
      notify(done);
    } catch (e) {
      setError(e);
      it.reload();
    } finally {
      setSaving(false);
    }
  }

  return (
    <Gate load={it} label="Building the itinerary">
      {(data) => (
        <>
          <h2 className="page-title">{span(...data.window)}</h2>
          <p className="muted">
            {editor
              ? "Drag a stop by its handle to reorder. Swipe a stop left to remove it. Times adjust when you change the order."
              : `Only ${nameOf(poll.editorId)} can change this plan. It updates here when they do.`}
          </p>
          <Stops
            stops={data.stops}
            editor={editor}
            saving={saving}
            onHold={setHeld}
            onMove={(stops, from, to) => {
              const next = stops.slice();
              const [item] = next.splice(from, 1);
              next.splice(to, 0, item);
              const before = next[to + 1]?.spotId ?? null;
              edit([{ op: "move", spotId: item.spotId, beforeSpotId: before }], next, "New order saved");
            }}
            onRemove={(stop) =>
              edit(
                [{ op: "remove", spotId: stop.spotId }],
                data.stops.filter((s) => s !== stop),
                `Removed ${spotsById.get(stop.spotId)?.name ?? "stop"}`,
              )
            }
          />
          {data.warnings?.length > 0 && (
            <ul className="warnings">
              {data.warnings.map((w) => (
                <li key={w}>{friendly(w, spotsById)}</li>
              ))}
            </ul>
          )}
          <ErrorNote error={error} compact />
        </>
      )}
    </Gate>
  );
}

function friendly(w, spotsById) {
  const text = String(w).replace(/spot (\d+)/g, (_, id) => spotsById.get(Number(id))?.name ?? `Stop ${id}`);
  return text.charAt(0).toUpperCase() + text.slice(1) + (/[.!]$/.test(text) ? "" : ".");
}

function Stops({ stops, editor, saving, onMove, onRemove, onHold }) {
  const { api, spotsById } = useApp();
  const list = useRef();
  const [drag, setDrag] = useState(null);
  const [settle, setSettle] = useState(false);
  const [open, setOpen] = useState(null);
  const swipe = useRef(null);
  const [swipeX, setSwipeX] = useState({ id: null, x: 0 });
  const [legs, setLegs] = useState({});
  const cache = useRef(new Map());

  // Travel time between consecutive stops, fetched from /routes and cached per pair.
  const pairs = stops.slice(1).map((s, i) => [spotsById.get(stops[i].spotId)?.nodeId, spotsById.get(s.spotId)?.nodeId]);
  const pairKey = pairs.map((p) => p.join("-")).join(",");
  useEffect(() => {
    for (const [a, b] of pairs) {
      const k = `${a}-${b}`;
      if (a == null || b == null || cache.current.has(k)) continue;
      cache.current.set(k, null);
      api
        .route(a, b)
        .then((r) => setLegs((l) => ({ ...l, [k]: r })))
        .catch(() => cache.current.delete(k));
    }
  }, [pairKey, api]); // eslint-disable-line react-hooks/exhaustive-deps

  const gap = (r) => (r.length > 1 ? r[1].top - r[0].top - r[0].h : 12);
  const shift = (j) => {
    if (!drag || j === drag.from) return 0;
    const s = drag.rects[drag.from].h + gap(drag.rects);
    if (drag.from < drag.to && j > drag.from && j <= drag.to) return -s;
    if (drag.to < drag.from && j >= drag.to && j < drag.from) return s;
    return 0;
  };

  function grab(e, i) {
    e.preventDefault();
    setOpen(null);
    const rects = [...list.current.children].map((el) => {
      const r = el.getBoundingClientRect();
      return { top: r.top, h: r.height };
    });
    setDrag({ from: i, to: i, y0: e.clientY, dy: 0, rects });
    onHold(true);
    e.currentTarget.setPointerCapture(e.pointerId);
  }
  function dragMove(e) {
    if (!drag) return;
    const dy = e.clientY - drag.y0;
    const r = drag.rects[drag.from];
    const centre = r.top + r.h / 2 + dy;
    const to = drag.rects.filter((q, j) => j !== drag.from && q.top + q.h / 2 < centre).length;
    setDrag((d) => ({ ...d, dy, to }));
  }
  function drop() {
    if (!drag) return;
    const { from, to } = drag;
    // Drop without animating the neighbours back, since the DOM order changes in the same frame.
    setSettle(true);
    setDrag(null);
    requestAnimationFrame(() => requestAnimationFrame(() => setSettle(false)));
    onHold(false);
    if (from !== to) onMove(stops, from, to);
  }
  function keyMove(e, i) {
    const to = e.key === "ArrowUp" ? i - 1 : e.key === "ArrowDown" ? i + 1 : null;
    if (to == null || to < 0 || to >= stops.length) return;
    e.preventDefault();
    onMove(stops, i, to);
  }

  function swipeStart(e, id) {
    if (!editor || stops.length < 2 || e.target.closest(".handle, .remove")) return;
    swipe.current = { id, x0: e.clientX, y0: e.clientY, base: open === id ? -REVEAL : 0, axis: null };
  }
  function swipeMove(e) {
    const s = swipe.current;
    if (!s) return;
    const dx = e.clientX - s.x0;
    const dy = e.clientY - s.y0;
    if (!s.axis && Math.hypot(dx, dy) > 8) {
      s.axis = Math.abs(dx) > Math.abs(dy) ? "x" : "y";
      if (s.axis === "x") e.currentTarget.setPointerCapture(e.pointerId);
    }
    if (s.axis === "x") setSwipeX({ id: s.id, x: Math.max(-REVEAL - 40, Math.min(0, s.base + dx)) });
  }
  function swipeEnd() {
    const s = swipe.current;
    swipe.current = null;
    if (!s) return;
    if (s.axis === "x") setOpen(swipeX.x < -REVEAL / 2 ? s.id : null);
    else if (!s.axis && open) setOpen(null);
    setSwipeX({ id: null, x: 0 });
  }

  return (
    <ol className={`stops ${settle ? "settle" : ""} ${saving ? "saving" : ""}`} ref={list}>
      {stops.map((stop, i) => {
        const spot = spotsById.get(stop.spotId);
        const prev = i > 0 ? spotsById.get(stops[i - 1].spotId) : null;
        const leg = prev && legs[`${prev.nodeId}-${spot?.nodeId}`];
        const dragging = drag?.from === i;
        const x = swipeX.id === stop.spotId ? swipeX.x : open === stop.spotId ? -REVEAL : 0;
        return (
          <li
            key={stop.spotId}
            className={`stop ${dragging ? "dragging" : ""}`}
            style={{ transform: `translateY(${dragging ? drag.dy : shift(i)}px)` }}
          >
            {editor && stops.length > 1 && (
              <button
                className="remove"
                tabIndex={0}
                onFocus={() => setOpen(stop.spotId)}
                onClick={() => {
                  setOpen(null);
                  onRemove(stop);
                }}
              >
                Remove
              </button>
            )}
            <div
              className={`stop-card ${swipeX.id === stop.spotId ? "swiping" : ""}`}
              style={{ transform: `translateX(${x}px)` }}
              onPointerDown={(e) => swipeStart(e, stop.spotId)}
              onPointerMove={swipeMove}
              onPointerUp={swipeEnd}
              onPointerCancel={swipeEnd}
            >
              <div className="stop-time">
                <strong>{span(stop.startSlot, stop.endSlot).split("–")[0]}</strong>
                <span>{span(stop.startSlot, stop.endSlot).split("–")[1]}</span>
              </div>
              <div className="stop-main">
                {i > 0 && (
                  <p className="leg">
                    {leg ? `${leg.minutes} min ${via(leg.modes)} from ${prev?.name}` : `From ${prev?.name}`}
                  </p>
                )}
                <strong>{spot?.name ?? `Spot ${stop.spotId}`}</strong>
                <span>
                  {(spot?.tags ?? []).map((t) => TAG_LABEL[t]).join(", ")}
                  {spot?.area ? ` in ${spot.area}` : ""}
                  {spot ? `, ${rupees(spot.priceLevel)}${spot.priceLevel ? " per person" : ""}` : ""}
                </span>
              </div>
              {editor && stops.length > 1 && (
                <button
                  className="handle"
                  aria-label={`Move ${spot?.name ?? "stop"}. Use the up and down arrow keys.`}
                  onPointerDown={(e) => grab(e, i)}
                  onPointerMove={dragMove}
                  onPointerUp={drop}
                  onPointerCancel={drop}
                  onKeyDown={(e) => keyMove(e, i)}
                >
                  <Icon name="grip" />
                </button>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function via(modes) {
  if (!modes?.length) return "away";
  if (modes.includes("metro")) return "by metro";
  if (modes.includes("bus")) return "by bus";
  return "on foot";
}
