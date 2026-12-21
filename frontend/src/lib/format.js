import { slotTime } from "../api/index.js";

export const TAGS = ["cafe", "movie", "park", "gaming", "food", "shopping"];
export const TAG_LABEL = {
  cafe: "Cafe",
  movie: "Movie",
  park: "Park",
  gaming: "Gaming",
  food: "Food",
  shopping: "Shopping",
};

// Transit-line colours: one per member, in a stable order for the group.
export const LINES = ["#8a3fa8", "#e0960f", "#2d6cdf", "#d2486e", "#0e8c9e", "#9a5b2e", "#5b6b2e", "#6d5ce0"];

export function lineColour(userId, ids) {
  const order = [...ids].sort((a, b) => num(a) - num(b));
  const i = order.indexOf(userId);
  return LINES[(i < 0 ? 0 : i) % LINES.length];
}
const num = (id) => Number(String(id).replace(/\D/g, "")) || 0;

export const span = (a, b) => `${slotTime(a)}–${slotTime(b)}`;

export function runs(selected) {
  const out = [];
  let start = null;
  for (let i = 0; i <= 48; i++) {
    const on = i < 48 && selected[i];
    if (on && start === null) start = i;
    if (!on && start !== null) {
      out.push([start, i]);
      start = null;
    }
  }
  return out;
}

export function longDate(iso) {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" });
}
export function shortDate(iso) {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
}
// "Sat 2 Jan" for one day, "Sat 2 Jan, Sun 3 Jan" for several.
export const dayList = (dates) => dates.map(shortDate).join(" · ");
// Half-hour slots as a length: 4 -> "2 hours", 5 -> "2½ hours", 1 -> "30 min".
export function hours(slots) {
  if (slots < 2) return `${slots * 30} min`;
  const h = Math.floor(slots / 2);
  return `${h}${slots % 2 ? "½" : ""} ${h === 1 && !(slots % 2) ? "hour" : "hours"}`;
}
export function clock(isoTime) {
  return new Date(isoTime).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false });
}

export const rupees = (n) => (n === 0 ? "Free" : `₹${n}`);

export function names(list) {
  if (list.length <= 1) return list.join("");
  return list.slice(0, -1).join(", ") + " and " + list[list.length - 1];
}
