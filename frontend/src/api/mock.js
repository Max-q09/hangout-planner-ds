// In-browser stand-in for the W2 + W3 API. It returns the same shapes as the real
// server (see docs/W2-API.md) so screens can be built and demoed without Python.
// Three sample friends read messages and answer polls on their own a few seconds later.
// Photos and files last until the page is reloaded.
// The ranking here is a rough fixture, not W3's algorithm.
import city from "./mock-city.json";
import { encodeSlots } from "./w2-client.js";

const KEY = "hangout.mock.db.v3";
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
  const db = { users: [], groups: [], polls: [], itineraries: {}, asks: [] };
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

// Mirrors the server: up to three separate times that suit the most people, never half or
// fewer. Then the earliest day and start.
function goodTimes(responses, dates) {
  const found = [];
  const all = Object.entries(responses);
  const asked = all.map(([, r]) => r.durationSlots).filter(Boolean);
  const duration = asked.length ? Math.min(...asked) : null;
  const length = duration ?? 4;
  const groups = [];
  dates.forEach((day, d) => {
    for (let start = 0; start + length <= 48; start++) {
      const need = ((1n << BigInt(length)) - 1n) << BigInt(start);
      const free = all.filter(([, r]) => (r.days ?? dates).includes(day) && (BigInt(r.slots) & need) === need);
      for (const limit of new Set(free.map(([, r]) => r.budgetMax))) {
        const group = free.filter(([, r]) => r.budgetMax >= limit);
        if (2 * group.length > all.length) groups.push({ day, d, start, group });
      }
    }
  });
  groups.sort((a, b) => b.group.length - a.group.length || a.d - b.d || a.start - b.start);
  for (const { day, start, group } of groups) {
    if (found.length && group.length < found[0].size) break;
    if (found.some((f) => f.date === day && start < f.planWindow[1] && f.planWindow[0] < start + length)) continue;
    const mask = group.reduce((m, [, r]) => m & BigInt(r.slots), (1n << 48n) - 1n);
    const runs = runsOf(mask, length);
    const planWindow = [start, duration ? start + duration : runs.find(([a, b]) => a <= start && start < b)[1]];
    const kept = group.map(([u]) => u);
    const leftOutIds = Object.keys(responses).filter((u) => !kept.includes(u)).sort();
    if (candidates(group, planWindow).length)
      found.push({ date: day, commonSlots: runs, planWindow, leftOutIds, duration, fallback: null, size: group.length });
  }
  const first = found.filter((f, i) => found.findIndex((x) => x.date === f.date) === i);
  return [...first, ...found.filter((f) => !first.includes(f))].slice(0, 3);
}
function runsOf(mask, length) {
  const out = [];
  let start = null;
  for (let i = 0; i <= 48; i++) {
    const on = i < 48 && (mask >> BigInt(i)) & 1n;
    if (on && start === null) start = i;
    if (!on && start !== null) {
      if (i - start >= length) out.push([start, i]);
      start = null;
    }
  }
  return out;
}

// Why there's no plan: what everyone shares, or the half-hour most people are free.
function common(responses, dates) {
  const all = Object.values(responses);
  const asked = all.map((r) => r.durationSlots).filter(Boolean);
  const duration = asked.length ? Math.min(...asked) : null;
  const runsFor = (rs) => runsOf(rs.reduce((m, r) => m & BigInt(r.slots), (1n << 48n) - 1n), duration ?? 4);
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
const planned = (poll) => poll.planWindow ? [poll.planWindow] : poll.commonSlots.map(([a, b]) => [a, poll.duration ? Math.min(b, a + poll.duration) : b]);

function candidates(rs, [ws, we]) {
  const cap = Math.min(...rs.map(([, r]) => r.budgetMax));
  const tags = new Set(rs.flatMap(([, r]) => r.activities));
  return city.spots.filter((s) => s.tags.some((t) => tags.has(t)) && s.priceLevel <= cap && s.opensAt <= ws && s.closesAt >= we);
}

function rank(poll) {
  const rs = Object.entries(poll.responses).filter(([u]) => !poll.leftOutIds?.includes(u));
  if (!poll.commonSlots.length) return { recommendations: [], diagnostics: { reason: "no_common_window" } };
  const [ws, we] = planned(poll)[0];
  const minBudget = Math.min(...rs.map(([, r]) => r.budgetMax));
  const scored = candidates(rs, [ws, we])
    .map((s) => {
      const perUser = {};
      for (const [uid, r] of rs) perUser[uid] = shortest(r.homeNodeId, s.nodeId);
      const mins = Object.values(perUser).map((p) => p.minutes);
      const share = rs.filter(([, r]) => r.activities.some((t) => s.tags.includes(t))).length / rs.length;
      const fit = minBudget ? 1 - s.priceLevel / minBudget : 1;
      const max = Math.max(...mins);
      const spread = max - Math.min(...mins);
      const fares = Object.values(perUser).map((p) => p.costRs);
      const fare = Math.max(...fares);
      const gap = fare - Math.min(...fares);
      // As on the server, a ₹20 fare weighs the same as an hour's travel.
      const score = 3 * share + fit - 2 * (max / 60) - spread / 60 - fare / 20 - 2 * (gap / 20);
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

// Different times first, then other places at those times.
function draftPlans(poll) {
  const times = goodTimes(poll.responses, poll.dates).map((t) => ({ ...t, recs: rank({ ...poll, ...t }).recommendations }));
  const plans = [];
  for (let turn = 0; turn < 3; turn++)
    for (const { recs, size: _size, ...time } of times) {
      const place = recs.find((r) => !plans.some((p) => p.spotId === r.spotId)) ?? (turn === 0 ? recs[0] : null);
      if (!place || plans.length === 3) continue;
      const trips = Object.fromEntries(Object.entries(place.perUser).map(([u, t]) => [u, { minutes: t.minutes, costRs: t.costRs }]));
      plans.push({
        date: time.date, commonSlots: time.commonSlots, window: time.planWindow, leftOutIds: time.leftOutIds,
        durationSlots: time.duration, spotId: place.spotId, trips, stops: itinerary({ ...poll, ...time }, place.spotId).stops,
      });
    }
  return plans;
}
const describe = (o) => ({
  date: o.date, commonSlots: o.commonSlots, planWindow: o.window, leftOutIds: o.leftOutIds, duration: o.durationSlots, fallback: null,
});

function itinerary(poll, first) {
  const recs = rank(poll).recommendations.sort((a, b) => (b.spotId === first) - (a.spotId === first));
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

const files = new Map();
const watchers = new Set();
const blank = {
  kind: "text", text: "", clientId: null, media: null, spotId: null, pollId: null, question: null, votes: {},
  forwarded: false, editedAt: null, deleted: false, reactions: {}, replyTo: null, starredBy: [], hiddenFor: [],
};
const without = (list, x) => list.filter((y) => y !== x);

export function mockApi(token = "") {
  const me = () => {
    const db = load();
    const user = db.users.find((u) => `mock-${u.id}` === token);
    if (!user) throw fail(401, "unauthorized", "Sign in first");
    return { db, user };
  };
  const byId = (db, id) => db.users.find((u) => u.id === id);
  const personView = (u) => ({
    id: u.id, username: u.username, about: u.about ?? "", photoId: u.photoId ?? null, online: true, lastSeen: null,
  });
  const profile = (u) => ({
    id: u.id, username: u.username, homeNodeId: u.homeNodeId, about: u.about ?? "", photoId: u.photoId ?? null,
  });
  const messageView = (db, g, m, uid) => {
    const { starredBy, hiddenFor, ...rest } = m;
    const to = m.replyTo && g.messages.find((x) => x.id === m.replyTo);
    return {
      ...rest,
      senderName: byId(db, m.senderId).username,
      starred: starredBy.includes(uid),
      replyTo: to
        ? { id: to.id, senderId: to.senderId, senderName: byId(db, to.senderId).username, text: to.text, kind: to.kind, deleted: to.deleted, spotId: to.spotId }
        : null,
    };
  };
  const visible = (g, uid) => g.messages.filter((m) => m.seq > (g.cleared?.[uid] ?? 0) && !m.hiddenFor.includes(uid));
  const groupView = (db, g, uid) => {
    const seen = visible(g, uid);
    const last = seen.at(-1);
    const peer = g.kind === "direct" ? byId(db, without(g.memberIds, uid)[0]) : null;
    const prefs = g.prefs?.[uid] ?? {};
    return {
      id: g.id,
      kind: g.kind,
      name: peer?.username ?? g.name,
      description: g.description ?? "",
      photoId: peer ? (peer.photoId ?? null) : (g.photoId ?? null),
      createdBy: g.createdBy,
      adminIds: g.adminIds,
      memberIds: g.memberIds,
      members: g.memberIds.map((id) => personView(byId(db, id))),
      openPollId: db.polls.find((p) => p.groupId === g.id && p.status === "open")?.id ?? null,
      invite: g.invite ?? null,
      invited: db.asks.filter((a) => a.groupId === g.id).map((a) => ({ id: a.id, username: byId(db, a.toId).username, fromId: a.fromId })),
      receipts: Object.fromEntries(
        g.memberIds.map((id) => [id, { read: g.read[id] ?? 0, delivered: g.messages.length, joined: g.joined?.[id] ?? 0 }]),
      ),
      lastMessage: last ? messageView(db, g, last, uid) : null,
      unread: seen.filter((m) => m.seq > (g.read[uid] ?? 0) && m.senderId !== uid && m.kind !== "system").length,
      muted: false, pinned: false, archived: false,
      ...prefs,
      ...(peer && { peerId: peer.id }),
    };
  };
  const memberGroup = (db, gid, uid) => {
    const g = db.groups.find((x) => x.id === gid);
    if (!g) throw fail(404, "group_not_found", "Group not found");
    if (!g.memberIds.includes(uid)) throw fail(403, "forbidden", "Only group members have access");
    return g;
  };
  const find = (g, mid) => {
    const m = g.messages.find((x) => x.id === mid);
    if (!m) throw fail(404, "message_not_found", "Message not found");
    return m;
  };
  const newGroup = (db, user, extra) => {
    const g = {
      id: `g${db.groups.length + 1}`, kind: "group", name: "", createdBy: user.id, adminIds: [user.id],
      memberIds: [user.id], messages: [], read: {}, ...extra,
    };
    db.groups.push(g);
    return g;
  };
  const post = (g, senderId, extra) => {
    const seq = g.messages.length + 1;
    const m = { ...structuredClone(blank), id: `${g.id}-m${seq}`, seq, groupId: g.id, senderId, sentAt: now(), ...extra };
    g.messages.push(m);
    g.read[senderId] = seq;
    return m;
  };

  // The live connection. Every change saves, then tells the open page.
  const tell = (event) => watchers.forEach((fn) => fn(event));
  const tellChat = (db, g, uid) => tell({ type: "chat", chat: groupView(db, g, uid) });
  const tellMessage = (db, g, m, uid) => {
    tell({ type: "message", message: messageView(db, g, m, uid) });
    tellChat(db, g, uid);
  };
  const tellPoll = (db, p, uid) => tell({ type: "hangout", poll: pollView(db, p, uid) });
  // Change one group as the signed-in user, save it, and tell the page.
  const change = (gid, fn) => {
    const { db, user } = me();
    const g = memberGroup(db, gid, user.id);
    const out = fn(g, db, user);
    save(db);
    tellChat(db, g, user.id);
    return out ?? groupView(db, g, user.id);
  };
  const changeMessage = (gid, mid, fn) => {
    const { db, user } = me();
    const g = memberGroup(db, gid, user.id);
    const m = find(g, mid);
    fn(m, user, g);
    save(db);
    tellMessage(db, g, m, user.id);
    return messageView(db, g, m, user.id);
  };
  const adminOnly = (g, user) => {
    if (!g.adminIds.includes(user.id)) throw fail(403, "forbidden", "Only group admins can do that");
  };
  const note = (g, uid, text) => post(g, uid, { kind: "system", text });

  // Sample friends answer two, four and six seconds after a poll starts.
  const autoAnswer = (db, p) => {
    if (p.status !== "open") return false;
    const g = db.groups.find((x) => x.id === p.groupId);
    let changed = false;
    FRIENDS.forEach((f, i) => {
      const u = db.users.find((x) => x.username === f.username);
      if (!g.memberIds.includes(u.id) || p.responses[u.id]) return;
      if (Date.now() - p.startedAt < (i + 1) * 2000) return;
      changed = true;
      p.responses[u.id] = {
        slots: encodeSlots(range(...f.slots)),
        days: p.dates,
        durationSlots: f.length,
        activities: f.activities,
        budgetMax: f.budget,
        homeNodeId: f.home,
      };
    });
    return changed;
  };
  const isVoting = (p) => p.status === "closed" && p.options?.length > 1 && p.chosen == null;
  const choosePlan = (db, p, i, uid) => {
    Object.assign(p, describe(p.options[i]), { chosen: i });
    db.itineraries[p.id] = itinerary(p, p.options[i].spotId);
    const g = db.groups.find((x) => x.id === p.groupId);
    const m = post(g, p.createdBy, { kind: "plan", pollId: p.id });
    tellPoll(db, p, uid);
    tellMessage(db, g, m, uid);
  };
  const leaders = (p) => {
    const counts = p.options.map((_, i) => Object.values(p.votes).filter((v) => v === i).length);
    const top = Math.max(...counts);
    return { top, lead: counts.flatMap((c, i) => (c && c === top ? [i] : [])) };
  };
  const countVotes = (db, p, uid) => {
    const people = db.groups.find((x) => x.id === p.groupId).memberIds.length;
    const { top, lead } = leaders(p);
    if (lead.length === 1 && (2 * top > people || Object.keys(p.votes).length === people)) choosePlan(db, p, lead[0], uid);
  };
  // Sample friends vote a few seconds after the plans appear.
  const autoVote = (db, p, uid) => {
    if (!isVoting(p)) return false;
    const g = db.groups.find((x) => x.id === p.groupId);
    const i = FRIENDS.findIndex((f, n) => {
      const id = db.users.find((x) => x.username === f.username).id;
      return g.memberIds.includes(id) && p.votes[id] === undefined && Date.now() - p.closedAt > (n + 1) * 4000;
    });
    if (i < 0) return false;
    p.votes[db.users.find((x) => x.username === FRIENDS[i].username).id] = i % p.options.length;
    countVotes(db, p, uid);
    return true;
  };
  const askView = (db, a) => ({
    id: a.id, fromId: a.fromId, toId: a.toId, groupId: a.groupId, sentAt: a.sentAt,
    fromName: byId(db, a.fromId).username, toName: byId(db, a.toId).username,
    groupName: db.groups.find((g) => g.id === a.groupId)?.name ?? null,
  });
  const myAsks = (db, uid) => db.asks.filter((a) => [a.fromId, a.toId].includes(uid)).map((a) => askView(db, a));
  const settleAsk = (db, a, uid) => {
    db.asks = db.asks.filter((x) => x.id !== a.id);
    let g = db.groups.find((x) => x.id === a.groupId);
    if (g) {
      g.memberIds.push(a.toId);
      note(g, a.toId, `${byId(db, a.toId).username} joined. ${byId(db, a.fromId).username} invited them`);
    } else g = newGroup(db, byId(db, a.fromId), { kind: "direct", adminIds: [], memberIds: [a.fromId, a.toId] });
    save(db);
    tell({ type: "asks", asks: myAsks(db, uid) });
    if (g.messages.length) tell({ type: "message", message: messageView(db, g, g.messages.at(-1), uid) });
    tellChat(db, g, uid);
    return g;
  };
  const pollView = (db, p, uid) => {
    const g = db.groups.find((x) => x.id === p.groupId);
    return {
      id: p.id,
      groupId: p.groupId,
      groupName: groupView(db, g, uid).name,
      createdBy: p.createdBy,
      date: p.date,
      dates: p.dates,
      durationSlots: p.duration ?? null,
      status: p.status,
      answeredIds: Object.keys(p.responses).sort(),
      pendingIds: p.status === "open" ? g.memberIds.filter((m) => !p.responses[m]).sort() : [],
      skippedIds: p.skippedIds ?? [],
      leftOutIds: p.leftOutIds ?? [],
      planWindow: p.planWindow ?? null,
      rsvps: p.rsvps ?? {},
      plan: db.itineraries[p.id] ?? null,
      voting: isVoting(p),
      options: p.options ?? [],
      chosen: p.chosen ?? null,
      votes: p.votes ?? {},
      voterIds: isVoting(p) ? [...g.memberIds].sort() : [],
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
  const changePoll = (pid, fn) => {
    const { db, user } = me();
    const p = access(db, pid, user.id);
    const out = fn(p, db, user);
    save(db);
    tellPoll(db, p, user.id);
    return out ?? pollView(db, p, user.id);
  };
  const myMessages = (keep) => {
    const { db, user } = me();
    return db.groups
      .filter((g) => g.memberIds.includes(user.id))
      .flatMap((g) => visible(g, user.id).filter((m) => !m.deleted && keep(m, user.id)).map((m) => messageView(db, g, m, user.id)))
      .sort((a, b) => b.sentAt.localeCompare(a.sentAt))
      .slice(0, 50);
  };

  const handlers = {
    map: () => city,
    route: (a, b) => shortest(Number(a), Number(b)),
    spots: (tag) => (tag ? city.spots.filter((s) => s.tags.includes(tag)) : city.spots),
    signup(username, _password, homeNodeId) {
      const db = load();
      if (!/^[A-Za-z0-9_]{1,32}$/.test(username || ""))
        throw fail(422, "invalid_input", "Use 1–32 letters, numbers or underscores");
      if (!homes.has(homeNodeId)) throw fail(422, "invalid_input", "Choose a home on the map");
      if (db.users.some((u) => u.username.toLowerCase() === username.toLowerCase()))
        throw fail(409, "duplicate_username", "Username already taken");
      const user = { id: `u${db.users.length + 1}`, username, homeNodeId };
      db.users.push(user);
      // Give a new account one ready-made group with the sample friends.
      const named = (name) => db.users.find((u) => u.username === name).id;
      const g = newGroup(db, user, { name: "After class", memberIds: [user.id, ...["diya", "aditya", "sana"].map(named)] });
      post(g, named("diya"), { text: "Free this Saturday?" });
      post(g, named("aditya"), { text: "Yes, after lunch." });
      post(g, named("sana"), { text: "Someone start a poll" });
      save(db);
      return { ...profile(user), token: `mock-${user.id}` };
    },
    // Sample data only: any password works, and none is stored.
    signIn(username) {
      const user = load().users.find((u) => u.username.toLowerCase() === username.toLowerCase());
      if (!user) throw fail(401, "wrong_login", "Wrong username or password");
      return { ...profile(user), token: `mock-${user.id}` };
    },
    signOut() {},
    me: () => profile(me().user),
    editMe(changes) {
      const { db, user } = me();
      Object.assign(user, changes);
      save(db);
      tell({ type: "person", person: personView(user) });
      return profile(user);
    },
    people(q) {
      const { db, user } = me();
      return db.users.filter((u) => u.id !== user.id && u.username.toLowerCase().includes(q.toLowerCase())).map(personView);
    },
    commonGroups(uid) {
      const { db, user } = me();
      return db.groups
        .filter((g) => g.kind === "group" && g.memberIds.includes(user.id) && g.memberIds.includes(uid))
        .map((g) => ({ id: g.id, name: g.name, photoId: g.photoId ?? null, memberIds: g.memberIds }));
    },

    groups() {
      const { db, user } = me();
      return db.groups.filter((g) => g.memberIds.includes(user.id)).map((g) => groupView(db, g, user.id));
    },
    group(gid) {
      const { db, user } = me();
      return groupView(db, memberGroup(db, gid, user.id), user.id);
    },
    create(name) {
      const { db, user } = me();
      const g = newGroup(db, user, { name });
      note(g, user.id, `${user.username} made this group`);
      save(db);
      tellChat(db, g, user.id);
      return groupView(db, g, user.id);
    },
    asks() {
      const { db, user } = me();
      return myAsks(db, user.id);
    },
    ask(username, groupId = null) {
      const { db, user } = me();
      const other = db.users.find((u) => u.username.toLowerCase() === String(username).toLowerCase());
      if (!other) throw fail(404, "unknown_username", "Unknown username");
      if (other.id === user.id) throw fail(422, "invalid_input", "Type someone else's username");
      if (groupId) {
        if (memberGroup(db, groupId, user.id).memberIds.includes(other.id)) throw fail(409, "duplicate_member", "Already in the group");
      } else {
        const open = db.groups.find((g) => g.kind === "direct" && g.memberIds.includes(user.id) && g.memberIds.includes(other.id));
        if (open) return { chat: groupView(db, open, user.id) };
      }
      if (db.asks.some((a) => a.toId === other.id && a.groupId === groupId && (groupId || a.fromId === user.id)))
        throw fail(409, "already_invited", "Already invited");
      db.asks.push({ id: `i${Date.now()}${db.asks.length}`, fromId: user.id, toId: other.id, groupId, sentAt: now() });
      save(db);
      tell({ type: "asks", asks: myAsks(db, user.id) });
      if (groupId) tellChat(db, memberGroup(db, groupId, user.id), user.id);
      return { chat: null };
    },
    acceptAsk(id) {
      const { db, user } = me();
      const a = db.asks.find((x) => x.id === id && x.toId === user.id);
      if (!a) throw fail(404, "ask_not_found", "That invite is no longer open");
      return groupView(db, settleAsk(db, a, user.id), user.id);
    },
    declineAsk(id) {
      const { db, user } = me();
      const a = db.asks.find((x) => x.id === id);
      if (!a) throw fail(404, "ask_not_found", "That invite is no longer open");
      db.asks = without(db.asks, a);
      save(db);
      tell({ type: "asks", asks: myAsks(db, user.id) });
      if (a.groupId) tellChat(db, memberGroup(db, a.groupId, user.id), user.id);
    },
    leave(gid) {
      const { db, user } = me();
      const g = memberGroup(db, gid, user.id);
      g.memberIds = without(g.memberIds, user.id);
      save(db);
      tell({ type: "chatGone", groupId: gid });
    },
    editGroup: (gid, changes) =>
      change(gid, (g, _db, user) => {
        adminOnly(g, user);
        Object.assign(g, changes);
      }),
    removeMember: (gid, uid) =>
      change(gid, (g, _db, user) => {
        adminOnly(g, user);
        g.memberIds = without(g.memberIds, uid);
        g.adminIds = without(g.adminIds, uid);
      }),
    setAdmin: (gid, uid, admin) =>
      change(gid, (g, _db, user) => {
        adminOnly(g, user);
        const next = admin ? [...new Set([...g.adminIds, uid])] : without(g.adminIds, uid);
        if (!next.length) throw fail(409, "last_admin", "A group needs at least one admin");
        g.adminIds = next;
      }),
    invite: (gid, reset) =>
      change(gid, (g) => {
        if (!g.invite || reset) g.invite = Math.random().toString(36).slice(2, 14);
        return { code: g.invite };
      }),
    invitation(code) {
      const { db, user } = me();
      const g = db.groups.find((x) => x.invite === code);
      if (!g) throw fail(404, "invite_not_found", "That invite no longer works");
      return { id: g.id, name: g.name, members: g.memberIds.length, joined: g.memberIds.includes(user.id) };
    },
    join(code) {
      const { db, user } = me();
      const g = db.groups.find((x) => x.invite === code);
      if (!g) throw fail(404, "invite_not_found", "That invite no longer works");
      if (!g.memberIds.includes(user.id)) {
        g.memberIds.push(user.id);
        note(g, user.id, `${user.username} joined with the invite link`);
        save(db);
      }
      tellChat(db, g, user.id);
      return groupView(db, g, user.id);
    },
    prefs: (gid, changes) =>
      change(gid, (g, _db, user) => {
        g.prefs = { ...g.prefs, [user.id]: { ...g.prefs?.[user.id], ...changes } };
      }),
    read: (gid) =>
      change(gid, (g, _db, user) => {
        g.read[user.id] = g.messages.length;
      }),
    clear(gid) {
      const out = change(gid, (g, _db, user) => {
        g.cleared = { ...g.cleared, [user.id]: g.messages.length };
      });
      tell({ type: "chatCleared", groupId: gid });
      return out;
    },
    typing: () => undefined,

    send(gid, body) {
      const { db, user } = me();
      const g = memberGroup(db, gid, user.id);
      if (typeof body === "string") body = { text: body };
      const { text = "", clientId = null, replyTo = null, spotId = null, question = null, mediaId, forwardOf } = body;
      let extra = { text, clientId, replyTo, spotId, question };
      if (spotId != null) extra.kind = "spot";
      if (question) extra.kind = "poll";
      if (mediaId) {
        const blob = files.get(mediaId);
        extra.kind = blob.type.startsWith("image/") ? "image" : body.seconds ? "audio" : "file";
        extra.media = {
          id: mediaId, type: blob.type, size: blob.size, name: body.fileName ?? null,
          width: body.width ?? null, height: body.height ?? null, seconds: body.seconds ?? null,
        };
      }
      if (forwardOf) {
        const from = find(memberGroup(db, forwardOf.split("-m")[0], user.id), forwardOf);
        extra = { clientId, kind: from.kind, text: from.text, media: from.media, spotId: from.spotId, forwarded: true };
      }
      const m = post(g, user.id, extra);
      save(db);
      tellMessage(db, g, m, user.id);
      return messageView(db, g, m, user.id);
    },
    messages(gid, before) {
      const { db, user } = me();
      const g = memberGroup(db, gid, user.id);
      const all = visible(g, user.id);
      const end = before ? all.findIndex((m) => m.id === before) : all.length;
      if (end < 0) throw fail(422, "invalid_input", "Unknown message cursor in this group");
      const start = Math.max(0, end - 30);
      return {
        messages: all.slice(start, end).map((m) => messageView(db, g, m, user.id)),
        nextBefore: start > 0 ? all[start].id : null,
      };
    },
    editMessage: (gid, mid, text) => changeMessage(gid, mid, (m) => Object.assign(m, { text, editedAt: now() })),
    deleteMessage(gid, mid, everyone) {
      changeMessage(gid, mid, (m, user) => {
        if (everyone) Object.assign(m, structuredClone(blank), { deleted: true });
        else m.hiddenFor.push(user.id);
      });
      if (!everyone) tell({ type: "messageGone", groupId: gid, id: mid });
    },
    react: (gid, mid, emoji) =>
      changeMessage(gid, mid, (m, user) => {
        if (emoji) m.reactions[user.id] = emoji;
        else delete m.reactions[user.id];
      }),
    star: (gid, mid, on) =>
      changeMessage(gid, mid, (m, user) => {
        m.starredBy = on ? [...without(m.starredBy, user.id), user.id] : without(m.starredBy, user.id);
      }),
    vote: (gid, mid, options) =>
      changeMessage(gid, mid, (m, user) => {
        if (options.length) m.votes[user.id] = options;
        else delete m.votes[user.id];
      }),
    search: (q) => myMessages((m) => m.kind !== "system" && m.text.toLowerCase().includes(q.toLowerCase())),
    starred: () => myMessages((m, uid) => m.starredBy.includes(uid)),
    gallery: (gid) => myMessages((m) => m.groupId === gid && ["image", "file"].includes(m.kind)),
    upload(blob) {
      const id = Math.random().toString(16).slice(2);
      files.set(id, blob);
      return { id, type: blob.type, size: blob.size };
    },
    media(id) {
      if (!files.has(id)) throw fail(404, "media_not_found", "File not found");
      return files.get(id);
    },

    polls(gid) {
      const { db, user } = me();
      memberGroup(db, gid, user.id);
      return db.polls.filter((p) => p.groupId === gid).reverse().map((p) => pollView(db, p, user.id));
    },
    hangouts() {
      const { db, user } = me();
      const mine = db.groups.filter((g) => g.memberIds.includes(user.id)).map((g) => g.id);
      return db.polls.filter((p) => mine.includes(p.groupId)).map((p) => pollView(db, p, user.id));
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
      const m = post(g, user.id, { kind: "hangout", pollId: p.id });
      save(db);
      tellPoll(db, p, user.id);
      tellMessage(db, g, m, user.id);
      return pollView(db, p, user.id);
    },
    status(pid) {
      const { db, user } = me();
      return pollView(db, access(db, pid, user.id), user.id);
    },
    respond: (pid, answer) =>
      changePoll(pid, (p, _db, user) => {
        if (p.status !== "open") throw fail(409, "poll_closed", "Poll has closed");
        const days = answer.days ?? p.dates;
        if (days.some((d) => !p.dates.includes(d))) throw fail(422, "invalid_input", "Choose days from the ones the poll offers");
        p.responses[user.id] = { ...answer, days, homeNodeId: answer.homeNodeId ?? user.homeNodeId };
      }),
    close: (pid, withoutPending) =>
      changePoll(pid, (p, db, user) => {
        if (p.createdBy !== user.id) throw fail(403, "forbidden", "Only the poll creator can close it");
        if (p.status !== "open") throw fail(409, "poll_closed", "Poll already closed");
        const g = db.groups.find((x) => x.id === p.groupId);
        const waiting = g.memberIds.filter((m) => !p.responses[m]);
        if (waiting.length && !withoutPending) throw fail(409, "missing_responses", "Waiting for every member");
        const options = draftPlans(p);
        if (options.length) Object.assign(p, describe(options[0]));
        else {
          const { date, common: c, fallback, duration } = common(p.responses, p.dates);
          Object.assign(p, { date, duration, commonSlots: c, fallback });
        }
        Object.assign(p, { status: "closed", skippedIds: waiting, options, votes: {}, chosen: null, closedAt: Date.now() });
        if (options.length === 1) {
          p.chosen = 0;
          db.itineraries[p.id] = itinerary(p, options[0].spotId);
        }
        const m = post(g, user.id, { kind: "plan", pollId: p.id });
        tellPoll(db, p, user.id);
        tellMessage(db, g, m, user.id);
      }),
    reopen: (pid) =>
      changePoll(pid, (p, db, user) => {
        if (p.createdBy !== user.id) throw fail(403, "forbidden", "Only the organiser can reopen this poll");
        if (p.status !== "closed") throw fail(409, "poll_not_closed", "Close the poll first");
        if (db.polls.some((x) => x.groupId === p.groupId && x.status === "open"))
          throw fail(409, "open_poll_exists", "One open poll per group");
        Object.assign(p, {
          status: "open", date: p.dates[0], commonSlots: [], planWindow: null, fallback: null, duration: null,
          skippedIds: [], leftOutIds: [], rsvps: {}, options: [], votes: {}, chosen: null, startedAt: Date.now(),
        });
        delete db.itineraries[pid];
        const g = db.groups.find((x) => x.id === p.groupId);
        tellMessage(db, g, note(g, user.id, `${user.username} reopened the poll so answers can change`), user.id);
      }),
    cancel: (pid) =>
      changePoll(pid, (p) => {
        p.status = "cancelled";
        p.responses = {};
      }),
    votePlan: (pid, option) =>
      changePoll(pid, (p, db, user) => {
        if (!isVoting(p)) throw fail(409, "vote_over", "There's no vote on this poll now");
        if (option == null) delete p.votes[user.id];
        else p.votes[user.id] = option;
        countVotes(db, p, user.id);
      }),
    finalize: (pid, option = null) =>
      changePoll(pid, (p, db, user) => {
        if (!isVoting(p)) throw fail(409, "vote_over", "There's no vote on this poll now");
        if (p.createdBy !== user.id) throw fail(403, "forbidden", "Only the organiser can finish the vote");
        const { lead } = leaders(p);
        if (!lead.length) throw fail(409, "no_votes", "Nobody has voted yet");
        if (option == null && lead.length > 1) throw fail(409, "tied_vote", "Several plans share the lead");
        if (option != null && !lead.includes(option)) throw fail(409, "not_leading", "Another plan has more votes");
        choosePlan(db, p, option ?? lead[0], user.id);
      }),
    rsvp: (pid, status) =>
      changePoll(pid, (p, _db, user) => {
        p.rsvps = { ...p.rsvps, [user.id]: status };
      }),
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
      tellPoll(db, p, user.id);
      return it;
    },
  };

  const api = {};
  for (const [name, fn] of Object.entries(handlers)) {
    api[name] = (...args) =>
      new Promise((resolve, reject) =>
        setTimeout(() => {
          try {
            const out = fn(...args);
            resolve(out instanceof Blob ? out : structuredClone(out));
          } catch (e) {
            reject(e);
          }
        }, LATENCY),
      );
  }
  // Plays the server's part of the live connection, and the friends reading and answering.
  api.connect = (onEvent, onStatus = () => {}) => {
    const hear = (event) => setTimeout(() => onEvent(structuredClone(event)));
    watchers.add(hear);
    setTimeout(() => {
      onStatus("live");
      onEvent({ type: "ready" });
    }, LATENCY);
    const friends = setInterval(() => {
      const { db, user } = me();
      const names = FRIENDS.map((f) => f.username);
      const read = db.groups.filter((g) => {
        if (!g.memberIds.includes(user.id)) return false;
        const behind = g.memberIds.filter((id) => names.includes(byId(db, id).username) && (g.read[id] ?? 0) < g.messages.length);
        behind.forEach((id) => (g.read[id] = g.messages.length));
        return behind.length;
      });
      const friendly = db.asks.find((a) => a.fromId === user.id && names.includes(byId(db, a.toId).username) && Date.now() - Date.parse(a.sentAt) > 3000);
      if (friendly) return settleAsk(db, friendly, user.id);
      const answered = db.polls.filter((p) => autoAnswer(db, p) || autoVote(db, p, user.id));
      if (!read.length && !answered.length) return;
      save(db);
      read.forEach((g) => tellChat(db, g, user.id));
      answered.forEach((p) => tellPoll(db, p, user.id));
    }, 1000);
    return () => {
      watchers.delete(hear);
      clearInterval(friends);
    };
  };
  return api;
}
