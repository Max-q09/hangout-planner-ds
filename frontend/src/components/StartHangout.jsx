import { useState } from "react";
import { useApp } from "../lib/app.js";
import { go } from "../lib/router.js";
import { shortDate } from "../lib/format.js";
import { Sheet } from "./Sheet.jsx";
import { ErrorNote } from "./States.jsx";

const iso = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
// The next 14 days to offer, starting tomorrow.
function upcoming() {
  return Array.from({ length: 14 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() + i + 1);
    return iso(d);
  });
}
// A weekend is the usual hangout, so start with the next Saturday and Sunday ticked.
const weekend = (days) => {
  const sat = days.find((d) => new Date(d + "T00:00:00").getDay() === 6);
  return sat ? days.filter((d) => new Date(d + "T00:00:00").getDay() === 6 || new Date(d + "T00:00:00").getDay() === 0).slice(0, 2) : days.slice(0, 1);
};
const MAX_DAYS = 7;

export function StartHangout({ open, onClose, gid }) {
  const { api } = useApp();
  const days = upcoming();
  const [picked, setPicked] = useState(() => new Set(weekend(days)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const p = await api.start(gid, days.filter((d) => picked.has(d)));
      go(`/p/${p.id}/answer`);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }
  return (
    <Sheet open={open} onClose={onClose} title="Plan a hangout">
      <form className="sheet-form" onSubmit={submit}>
        <div className="field">
          <span>Which days could work?</span>
          <div className="chips small" role="group" aria-label="Days to offer">
            {days.map((d) => (
              <button
                type="button"
                key={d}
                className={`chip ${picked.has(d) ? "on" : ""}`}
                aria-pressed={picked.has(d)}
                onClick={() =>
                  setPicked((cur) => {
                    const n = new Set(cur);
                    if (n.has(d)) n.delete(d);
                    else if (n.size < MAX_DAYS) n.add(d);
                    return n;
                  })
                }
              >
                {shortDate(d)}
              </button>
            ))}
          </div>
          <small>
            Offer up to {MAX_DAYS} days. Everyone says which they can make and how long to hang out. Then you all
            vote on up to three plans that suit everyone who answered, or most of you if none does.
          </small>
        </div>
        <ErrorNote error={error} compact />
        <button className="btn primary wide" disabled={picked.size === 0 || busy}>
          {busy ? "Starting…" : "Start poll"}
        </button>
      </form>
    </Sheet>
  );
}
