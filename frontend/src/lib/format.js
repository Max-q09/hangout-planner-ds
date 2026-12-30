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
export const dayList = (dates) => dates.map((d) => shortDate(d).replace(",", "")).join(", ");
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

// ---------- Chat ----------

export const userColour = (id) => LINES[num(id) % LINES.length];

const dayStart = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
export const daysAgo = (isoTime) => Math.round((dayStart(new Date()) - dayStart(new Date(isoTime))) / 864e5);

// "Today", "Yesterday", "Monday" or "12 December".
export function dayName(isoTime) {
  const n = daysAgo(isoTime);
  const d = new Date(isoTime);
  if (n <= 0) return "Today";
  if (n === 1) return "Yesterday";
  if (n < 7) return d.toLocaleDateString("en-IN", { weekday: "long" });
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "long", ...(sameYear ? {} : { year: "numeric" }) });
}
export const listTime = (isoTime) => {
  const n = daysAgo(isoTime);
  if (n <= 0) return clock(isoTime);
  if (n < 7) return dayName(isoTime);
  return new Date(isoTime).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
};
export function lastSeen(person) {
  if (!person) return "";
  if (person.online) return "Online";
  if (!person.lastSeen) return "Offline";
  const n = daysAgo(person.lastSeen);
  const day = n <= 0 ? "" : n === 1 ? "yesterday " : `${dayName(person.lastSeen)} `;
  return `Last seen ${day}at ${clock(person.lastSeen)}`;
}
export const minutes = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
export const fileSize = (n) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1048576).toFixed(1)} MB`);
export const todayIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

// One line describing a message, for the chat list, replies and notifications.
export function preview(m, spotsById) {
  if (!m) return "";
  if (m.deleted) return "Message deleted";
  const text = m.text;
  switch (m.kind) {
    case "image":
      return text || "Photo";
    case "audio":
      return "Voice message";
    case "file":
      return text || m.media?.name || "File";
    case "spot":
      return spotsById?.get(m.spotId)?.name ?? "A place";
    case "poll":
      return m.question?.text ?? text;
    case "hangout":
      return "Started a hangout poll";
    case "plan":
      return "There's news on the hangout plan";
    default:
      return text;
  }
}

// Everyone who should have this message, and how far it got.
export function progress(chat, message, me) {
  const who = chat.memberIds.filter((u) => u !== me && (chat.receipts[u]?.joined ?? 0) < message.seq);
  const read = who.filter((u) => chat.receipts[u].read >= message.seq);
  const delivered = who.filter((u) => chat.receipts[u].delivered >= message.seq);
  const state = !who.length ? "sent" : read.length === who.length ? "read" : delivered.length === who.length ? "delivered" : "sent";
  return { state, who, read, delivered };
}
export const slotStart = (i) => slotTime(i);
