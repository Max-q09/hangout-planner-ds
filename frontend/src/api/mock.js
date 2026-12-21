// In-browser stand-in for the W2 + W3 API. It returns the same shapes as the real
// server (see docs/W2-API.md) so screens can be built and demoed without Python.
// Three sample friends answer polls on their own a few seconds after one starts.
// The ranking here is a rough fixture, not W3's algorithm.
import city from "./mock-city.json";
import { encodeSlots } from "./w2-client.js";

const KEY = "hangout.mock.db.v1";
const LATENCY = 250;
const FRIENDS = [
  { username: "diya", home: 59, slots: [22, 40], length: 6, activities: ["cafe", "park"], budget: 600 },
  { username: "aditya", home: 87, slots: [24, 42], length: 8, activities: ["food", "gaming"], budget: 550 },
  { username: "sana", home: 104, slots: [20, 38], length: 6, activities: ["cafe", "food", "shopping"], budget: 650 },
  { username: "neha", home: 117, slots: [26, 44], length: 4, activities: ["movie"], budget: 400 },
];

const fail = (status, code, message) => Object.assign(new Error(message), { status, code });
const range = (a, b) => Array.from({ length: b - a }, (_, i) => a + i);
const now = () => new Date().toISOString();
const homes = new Set(city.nodes.filter((n) => n.kind === "home").map((n) => n.id));

function load() {
  try {
    const db = JSON.parse(localStorage.getItem(KEY));
    if (db) return db;
  } catch {
    /* start fresh */
  }
  const db = { users: [], groups: [], polls: [], itineraries: {} };
  for (const f of FRIENDS) db.users.push({ id: `u${db.users.length + 1}`, username: f.username, homeNodeId: f.home });
  return db;
}
const save = (db) => localStorage.setItem(KEY, JSON.stringify(db));

// Dijkstra on minutes, with plain arrays. Fine for a 150-node fixture.
function shortest(from, to) {
  const n = city.nodes.length;
  const dist = Array(n).fill(Infinity);
  const prev = Array(n).fill(-1);
  const done = Array(n).fill(false);
  dist[from] = 0;
  for (let k = 0; k < n; k++) {
    let u = -1;
    for (let i = 0; i < n; i++) if (!done[i] && (u < 0 || dist[i] < dist[u])) u = i;
    if (u < 0 || dist[u] === Infinity) break;
    done[u] = true;
    for (const e of city.edges) {
      const v = e.from === u ? e.to : e.to === u ? e.from : -1;
      if (v >= 0 && dist[u] + e.minutes < dist[v]) {
        dist[v] = dist[u] + e.minutes;
        prev[v] = u;
      }
    }
  }
  const path = [];
  for (let v = to; v >= 0; v = prev[v]) path.unshift(v);
  let cost = 0;
  for (let i = 1; i < path.length; i++) {
    const e = city.edges.find(
      (x) => (x.from === path[i - 1] && x.to === path[i]) || (x.to === path[i - 1] && x.from === path[i]),
    );
    cost += e ? e.costRs : 0;
  }
  return { minutes: dist[to], costRs: cost, path };
}

// Mirrors the server: the first day everyone can make with a shared run as long as the
// shortest length anyone asked for. Otherwise the half-hour most people are free.
function common(responses, dates) {
  const all = Object.values(responses);
  const asked = all.map((r) => r.durationSlots).filter(Boolean);
  const duration = asked.length ? Math.min(...asked) : null;
  const runsFor = (rs) => {
    let mask = (1n << 48n) - 1n;
    for (const r of rs) mask &= BigInt(r.slots);
    const out = [];
    let start = null;
    for (let i = 0; i <= 48; i++) {
      const on = i < 48 && (mask >> BigInt(i)) & 1n;
      if (on && start === null) start = i;
      if (!on && start !== null) {
        if (i - start >= (duration ?? 4)) out.push([start, i]);
        start = null;
      }
    }
    return out;
  };
  const daysOf = (r) => r.days ?? dates;
  for (const day of dates) {
    const here = all.filter((r) => daysOf(r).includes(day));
    if (here.length < all.length) continue;
    const out = runsFor(here);
    if (out.length) return { date: day, common: out, fallback: null, duration };
  }
  let top = null;
  for (const day of dates) {
    const here = all.filter((r) => daysOf(r).includes(day));
    for (let i = 0; i < 48; i++) {
      const c = here.filter((r) => (BigInt(r.slots) >> BigInt(i)) & 1n).length;
      if (c > 0 && (!top || c > top.c)) top = { c, day, i };
    }
  }
  return {
    date: top?.day ?? dates[0],
    common: [],
    fallback: top ? { startSlot: top.i, endSlot: top.i + 1, availableCount: top.c } : null,
    duration,
  };
}
// The part of a shared run the plan uses.
const planned = (poll) => poll.commonSlots.map(([a, b]) => [a, poll.duration ? Math.min(b, a + poll.duration) : b]);

function rank(poll) {
  const rs = Object.entries(poll.responses);
  if (!poll.commonSlots.length) return { recommendations: [], diagnostics: { reason: "no_common_window" } };
  const [ws, we] = planned(poll)[0];
  const minBudget = Math.min(...rs.map(([, r]) => r.budgetMax));
  const tags = new Set(rs.flatMap(([, r]) => r.activities));
  const scored = city.spots
    .filter((s) => s.tags.some((t) => tags.has(t)) && s.priceLevel <= minBudget && s.opensAt <= ws && s.closesAt >= we)
    .map((s) => {
      const perUser = {};
      for (const [uid, r] of rs) perUser[uid] = shortest(r.homeNodeId, s.nodeId);
      const mins = Object.values(perUser).map((p) => p.minutes);
      const share = rs.filter(([, r]) => r.activities.some((t) => s.tags.includes(t))).length / rs.length;
      const fit = minBudget ? 1 - s.priceLevel / minBudget : 1;
      const max = Math.max(...mins);
      const spread = max - Math.min(...mins);
      const score = 3 * share + fit - 2 * (max / 60) - spread / 60;
      return { spotId: s.id, score: Math.round(score * 100) / 100, perUser, window: [ws, we], spot: s };
    })
    .sort((a, b) => b.score - a.score)
    .slice(0, 3)
    .map((r, i) => ({ ...r, rank: i + 1 }));
  return {
    recommendations: scored,
    diagnostics: { window: [ws, we], members: rs.length, minBudget, reason: scored.length ? null : "no_spot_in_budget" },
  };
}

function itinerary(poll) {
  const recs = rank(poll).recommendations;
  if (!recs.length) return null;
  const [ws, we] = planned(poll)[0];
  const stops = [];
  let t = ws;
  for (const r of recs) {
    if (t + 3 > we) break;
    stops.push({ spotId: r.spotId, startSlot: t, endSlot: t + 3 });
    t += 4;
  }
  return { pollId: poll.id, stops, window: [ws, we], warnings: [] };
}

function retime(it) {
  let t = it.window[0];
  it.stops = it.stops.map((s) => {
    const len = s.endSlot - s.startSlot;
    const out = { ...s, startSlot: t, endSlot: t + len };
    t += len + 1;
    return out;
  });
  it.warnings = t - 1 > it.window[1] ? ["The last stop runs past the end of the common window."] : [];
}

export function mockApi(token = "") {
  const me = () => {
    const db = load();
    const user = db.users.find((u) => `mock-${u.id}` === token);
    if (!user) throw fail(401, "unauthorized", "Supply your signup bearer token");
    return { db, user };
  };
  const groupView = (db, g) => ({
    id: g.id,
    name: g.name,
    createdBy: g.createdBy,
    memberIds: [...g.memberIds].sort(),
    members: [...g.memberIds].sort().map((id) => ({ id, username: db.users.find((u) => u.id === id).username })),
    openPollId: db.polls.find((p) => p.groupId === g.id && p.status === "open")?.id ?? null,
  });
  const memberGroup = (db, gid, uid) => {
    const g = db.groups.find((x) => x.id === gid);
    if (!g) throw fail(404, "group_not_found", "Group not found");
    if (!g.memberIds.includes(uid)) throw fail(403, "forbidden", "Only group members have access");
    return g;
  };
  // Sample friends answer two, four and six seconds after a poll starts.
  const autoAnswer = (db, p) => {
    if (p.status !== "open") return;
    const g = db.groups.find((x) => x.id === p.groupId);
    FRIENDS.forEach((f, i) => {
      const u = db.users.find((x) => x.username === f.username);
      if (!g.memberIds.includes(u.id) || p.responses[u.id]) return;
      if (Date.now() - p.startedAt < (i + 1) * 2000) return;
      p.responses[u.id] = {
        slots: encodeSlots(range(...f.slots)),
        days: p.dates ?? [p.date],
        durationSlots: f.length,
        activities: f.activities,
        budgetMax: f.budget,
        homeNodeId: f.home,
      };
    });
  };
  const pollView = (db, p, uid) => {
    autoAnswer(db, p);
    const g = db.groups.find((x) => x.id === p.groupId);
    return {
      id: p.id,
      groupId: p.groupId,
      createdBy: p.createdBy,
      date: p.date,
      dates: p.dates ?? [p.date],
      durationSlots: p.duration ?? null,
      status: p.status,
      answeredIds: Object.keys(p.responses).sort(),
      pendingIds: p.status === "open" ? g.memberIds.filter((m) => !p.responses[m]).sort() : [],
      editorId: p.createdBy,
      myResponse: p.responses[uid] ?? null,
      commonSlots: p.commonSlots,
      fallback: p.fallback,
      timeZone: "Asia/Kolkata",
    };
  };
  const access = (db, pid, uid) => {
    const p = db.polls.find((x) => x.id === pid);
    if (!p) throw fail(404, "poll_not_found", "Poll not found");
    memberGroup(db, p.groupId, uid);
    return p;
  };

  const handlers = {
    map: () => city,
    route: (a, b) => shortest(Number(a), Number(b)),
    spots: (tag) => (tag ? city.spots.filter((s) => s.tags.includes(tag)) : city.spots),
    signup(username, homeNodeId) {
      const db = load();
      if (!/^[A-Za-z0-9_]{1,32}$/.test(username || ""))
        throw fail(422, "invalid_input", "Use 1–32 letters, numbers or underscores");
      if (!homes.has(homeNodeId)) throw fail(422, "invalid_input", "Choose a home on the map");
      if (db.users.some((u) => u.username.toLowerCase() === username.toLowerCase()))
        throw fail(409, "duplicate_username", "Username already taken");
      const user = { id: `u${db.users.length + 1}`, username, homeNodeId };
      db.users.push(user);
      // Give a new account one ready-made group with the sample friends.
      const g = { id: `g${db.groups.length + 1}`, name: "After class", createdBy: user.id, messages: [] };
      g.memberIds = [user.id, ...db.users.filter((u) => ["diya", "aditya", "sana"].includes(u.username)).map((u) => u.id)];
      [
        ["diya", "Free this Saturday?"],
        ["aditya", "Yes, after lunch."],
        ["sana", "Someone start a poll"],
      ].forEach(([name, text], i) =>
        g.messages.push({
          id: `${g.id}-m${i + 1}`,
          groupId: g.id,
          senderId: db.users.find((u) => u.username === name).id,
          text,
          sentAt: now(),
        }),
      );
      db.groups.push(g);
      save(db);
      return { ...user, token: `mock-${user.id}` };
    },
    me: () => me().user,
    groups() {
      const { db, user } = me();
      return db.groups.filter((g) => g.memberIds.includes(user.id)).map((g) => groupView(db, g));
    },
    group(gid) {
      const { db, user } = me();
      return groupView(db, memberGroup(db, gid, user.id));
    },
    create(name) {
      const { db, user } = me();
      const g = { id: `g${db.groups.length + 1}`, name, createdBy: user.id, memberIds: [user.id], messages: [] };
      db.groups.push(g);
      save(db);
      return groupView(db, g);
    },
    add(gid, username) {
      const { db, user } = me();
      const g = memberGroup(db, gid, user.id);
      const other = db.users.find((u) => u.username.toLowerCase() === String(username).toLowerCase());
      if (!other) throw fail(404, "unknown_username", "Unknown username");
      if (g.memberIds.includes(other.id)) throw fail(409, "duplicate_member", "Already in the group");
      g.memberIds.push(other.id);
      save(db);
      return groupView(db, g);
    },
    leave(gid) {
      const { db, user } = me();
      const g = memberGroup(db, gid, user.id);
      g.memberIds = g.memberIds.filter((m) => m !== user.id);
      save(db);
    },
    send(gid, text) {
      const { db, user } = me();
      const g = memberGroup(db, gid, user.id);
      const m = { id: `${g.id}-m${g.messages.length + 1}`, groupId: g.id, senderId: user.id, text, sentAt: now() };
      g.messages.push(m);
      save(db);
      return m;
    },
    messages(gid, before) {
      const { db, user } = me();
      const g = memberGroup(db, gid, user.id);
      const end = before ? g.messages.findIndex((m) => m.id === before) : g.messages.length;
      if (end < 0) throw fail(422, "invalid_input", "Unknown message cursor in this group");
      const start = Math.max(0, end - 30);
      return { messages: g.messages.slice(start, end), nextBefore: start > 0 ? g.messages[start].id : null };
    },
    polls(gid) {
      const { db, user } = me();
      memberGroup(db, gid, user.id);
      const out = db.polls
        .filter((p) => p.groupId === gid)
        .reverse()
        .map((p) => pollView(db, p, user.id));
      save(db);
      return out;
    },
    start(gid, days) {
      const dates = [...new Set(Array.isArray(days) ? days : [days])].sort();
      const { db, user } = me();
      const g = memberGroup(db, gid, user.id);
      if (db.polls.some((p) => p.groupId === g.id && p.status === "open"))
        throw fail(409, "open_poll_exists", "One open poll per group");
      const p = {
        id: `p${db.polls.length + 1}`,
        groupId: g.id,
        createdBy: user.id,
        date: dates[0],
        dates,
        status: "open",
        responses: {},
        commonSlots: [],
        fallback: null,
        startedAt: Date.now(),
      };
      db.polls.push(p);
      save(db);
      return pollView(db, p, user.id);
    },
    status(pid) {
      const { db, user } = me();
      const p = access(db, pid, user.id);
      const out = pollView(db, p, user.id);
      save(db);
      return out;
    },
    respond(pid, answer) {
      const { db, user } = me();
      const p = access(db, pid, user.id);
      if (p.status !== "open") throw fail(409, "poll_closed", "Poll has closed");
      const days = answer.days ?? p.dates;
      if (days.some((d) => !p.dates.includes(d))) throw fail(422, "invalid_input", "Choose days from the ones the poll offers");
      p.responses[user.id] = { ...answer, days, homeNodeId: answer.homeNodeId ?? user.homeNodeId };
      const out = pollView(db, p, user.id);
      save(db);
      return out;
    },
    close(pid) {
      const { db, user } = me();
      const p = access(db, pid, user.id);
      if (p.createdBy !== user.id) throw fail(403, "forbidden", "Only the poll creator can close it");
      if (p.status !== "open") throw fail(409, "poll_closed", "Poll already closed");
      autoAnswer(db, p);
      const g = db.groups.find((x) => x.id === p.groupId);
      if (g.memberIds.some((m) => !p.responses[m])) throw fail(409, "missing_responses", "Waiting for every member");
      const { date, common: c, fallback, duration } = common(p.responses, p.dates);
      p.date = date;
      p.duration = duration;
      p.commonSlots = c;
      p.fallback = fallback;
      p.status = "closed";
      const it = c.length ? itinerary(p) : null;
      if (it) db.itineraries[p.id] = it;
      save(db);
      return pollView(db, p, user.id);
    },
    results(pid) {
      const { db, user } = me();
      const p = access(db, pid, user.id);
      if (p.status !== "closed") throw fail(409, "poll_not_closed", "Close the poll first");
      return { pollId: pid, commonSlots: p.commonSlots, fallback: p.fallback, ...rank(p) };
    },
    itinerary(pid) {
      const { db, user } = me();
      access(db, pid, user.id);
      const it = db.itineraries[pid];
      if (!it) throw fail(409, "no_recommendation", "No feasible itinerary for this poll");
      return it;
    },
    edit(pid, ops) {
      const { db, user } = me();
      const p = access(db, pid, user.id);
      if (p.createdBy !== user.id) throw fail(403, "forbidden", "Only the designated editor may edit this itinerary");
      const it = structuredClone(db.itineraries[pid]);
      for (const op of ops) {
        const i = it.stops.findIndex((s) => s.spotId === op.spotId);
        if (i < 0) throw fail(422, "invalid_input", "Unknown itinerary stop");
        const [stop] = it.stops.splice(i, 1);
        if (op.op === "remove") {
          if (!it.stops.length) throw fail(409, "conflict", "Cannot remove the last stop");
          continue;
        }
        const j = op.beforeSpotId == null ? it.stops.length : it.stops.findIndex((s) => s.spotId === op.beforeSpotId);
        it.stops.splice(j < 0 ? it.stops.length : j, 0, stop);
      }
      retime(it);
      db.itineraries[pid] = it;
      save(db);
      return it;
    },
  };

  const api = {};
  for (const [name, fn] of Object.entries(handlers)) {
    api[name] = (...args) =>
      new Promise((resolve, reject) =>
        setTimeout(() => {
          try {
            resolve(structuredClone(fn(...args)));
          } catch (e) {
            reject(e);
          }
        }, LATENCY),
      );
  }
  return api;
}
