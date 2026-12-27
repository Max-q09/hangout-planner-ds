import { slotStart } from "./format.js";

// An .ics file for the plan, which phone and desktop calendars both open.
const plain = (t) => String(t).replace(/[\\;,]/g, "\\$&").replace(/\n/g, "\\n");
const local = (date, slot) => {
  const day = new Date(date + "T00:00:00");
  day.setMinutes(slot * 30);
  const p = (n) => String(n).padStart(2, "0");
  return `${day.getFullYear()}${p(day.getMonth() + 1)}${p(day.getDate())}T${p(day.getHours())}${p(day.getMinutes())}00`;
};

export function invite(poll, groupName, spotsById) {
  const { stops } = poll.plan;
  const name = (s) => spotsById.get(s.spotId)?.name ?? `Spot ${s.spotId}`;
  const first = spotsById.get(stops[0].spotId);
  const zone = "TZID=Asia/Kolkata";
  return [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Hangout//EN",
    "BEGIN:VTIMEZONE",
    "TZID:Asia/Kolkata",
    "BEGIN:STANDARD",
    "DTSTART:19700101T000000",
    "TZOFFSETFROM:+0530",
    "TZOFFSETTO:+0530",
    "END:STANDARD",
    "END:VTIMEZONE",
    "BEGIN:VEVENT",
    `UID:${poll.id}-${poll.groupId}@hangout.local`,
    `DTSTAMP:${new Date().toISOString().replace(/[-:]|\.\d+/g, "")}`,
    `DTSTART;${zone}:${local(poll.date, stops[0].startSlot)}`,
    `DTEND;${zone}:${local(poll.date, stops.at(-1).endSlot)}`,
    `SUMMARY:${plain(`${groupName}: ${name(stops[0])}`)}`,
    `LOCATION:${plain([first?.name, first?.area].filter(Boolean).join(", "))}`,
    `DESCRIPTION:${plain(stops.map((s) => `${slotStart(s.startSlot)} ${name(s)}`).join("\n"))}`,
    "END:VEVENT",
    "END:VCALENDAR",
    "",
  ].join("\r\n");
}
