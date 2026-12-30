import { useSyncExternalStore } from "react";

// Everything the server pushes, in one place. Screens read it with useChats() and never
// poll. After a dropped connection the "ready" event reloads whatever is on screen.
const empty = {
  status: "connecting",
  loaded: false,
  error: null,
  chats: new Map(),
  polls: new Map(),
  asks: [], // invites to a chat or group that nobody has answered
  threads: new Map(), // chatId -> { list, older, pending }
  typing: new Map(), // chatId -> Map(userId -> time it lapses)
};

const newId = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");

export class ChatStore {
  constructor(api, me, { onMessage, onSignedOut } = {}) {
    this.api = api;
    this.me = me;
    this.onMessage = onMessage;
    this.onSignedOut = onSignedOut;
    this.state = empty;
    this.listeners = new Set();
    this.drafts = new Map();
    this.subscribe = (fn) => {
      this.listeners.add(fn);
      return () => this.listeners.delete(fn);
    };
    this.get = () => this.state;
  }

  start() {
    const stop = this.api.connect(
      (e) => this.receive(e),
      (status) => (status === "signedout" ? this.onSignedOut?.() : this.set({ status })),
    );
    const sweep = setInterval(() => this.sweepTyping(), 1000);
    return () => {
      stop();
      clearInterval(sweep);
    };
  }

  set(patch) {
    this.state = { ...this.state, ...patch };
    this.listeners.forEach((fn) => fn());
  }
  put(table, key, value) {
    const next = new Map(this.state[table]);
    if (value === undefined) next.delete(key);
    else next.set(key, value);
    this.set({ [table]: next });
  }

  receive(e) {
    switch (e.type) {
      case "ready":
        this.refresh();
        break;
      case "chat":
        this.put("chats", e.chat.id, e.chat);
        break;
      case "chatGone":
        this.put("chats", e.groupId);
        this.put("threads", e.groupId);
        break;
      case "chatCleared":
        this.put("threads", e.groupId, { list: [], older: null, pending: [] });
        break;
      case "message": {
        const known = this.state.threads.get(e.message.groupId)?.list.some((m) => m.id === e.message.id);
        this.upsert(e.message);
        this.stopTyping(e.message.groupId, e.message.senderId);
        const last = this.state.chats.get(e.message.groupId)?.lastMessage;
        const fresh = !known && (!last || e.message.seq > last.seq);
        if (fresh && e.message.senderId !== this.me && e.message.kind !== "system") this.onMessage?.(e.message);
        break;
      }
      case "messageGone":
        this.thread(e.groupId, (t) => ({ ...t, list: t.list.filter((m) => m.id !== e.id) }));
        break;
      case "receipt": {
        const chat = this.state.chats.get(e.groupId);
        if (chat)
          this.put("chats", chat.id, { ...chat, receipts: { ...chat.receipts, [e.userId]: e.receipt } });
        break;
      }
      case "person": {
        const chats = new Map(this.state.chats);
        for (const [id, c] of chats)
          if (c.memberIds.includes(e.person.id))
            chats.set(id, { ...c, members: c.members.map((m) => (m.id === e.person.id ? e.person : m)) });
        this.set({ chats });
        break;
      }
      case "typing": {
        const people = new Map(this.state.typing.get(e.groupId));
        people.set(e.userId, Date.now() + 5000);
        this.put("typing", e.groupId, people);
        break;
      }
      case "asks":
        this.set({ asks: e.asks });
        break;
      case "hangout":
        this.setPoll(e.poll);
        break;
      default:
    }
  }

  async refresh() {
    try {
      const [chats, polls, asks] = await Promise.all([this.api.groups(), this.api.hangouts(), this.api.asks()]);
      this.set({
        chats: new Map(chats.map((c) => [c.id, c])),
        polls: new Map(polls.map((p) => [p.id, p])),
        asks,
        loaded: true,
        error: null,
      });
      await Promise.all([...this.state.threads.keys()].map((gid) => this.open(gid, true)));
      this.retryAll();
    } catch (error) {
      this.set({ error });
    }
  }

  setPoll(poll) {
    this.put("polls", poll.id, { ...this.state.polls.get(poll.id), ...poll });
  }

  // ---------- Messages ----------

  thread(gid, change) {
    const t = this.state.threads.get(gid);
    if (t) this.put("threads", gid, change(t));
  }

  // Load the newest page. If the connection was down long enough that it no longer meets
  // what we have, start again from the new page and let scrolling fetch the rest.
  async open(gid, force = false) {
    const had = this.state.threads.get(gid);
    if (had && !force) return;
    const page = await this.api.messages(gid);
    const now = this.state.threads.get(gid);
    const ids = new Set(page.messages.map((m) => m.id));
    const meets = now?.list.some((m) => ids.has(m.id));
    const kept = meets ? now.list.filter((m) => !ids.has(m.id)) : [];
    this.put("threads", gid, {
      list: [...kept, ...page.messages].sort((a, b) => a.seq - b.seq),
      older: meets ? now.older : page.nextBefore,
      pending: now?.pending ?? [],
    });
  }

  async loadOlder(gid) {
    const t = this.state.threads.get(gid);
    if (!t?.older || t.busy) return false;
    this.thread(gid, (x) => ({ ...x, busy: true }));
    try {
      const page = await this.api.messages(gid, t.older);
      this.thread(gid, (x) => {
        const ids = new Set(x.list.map((m) => m.id));
        return { ...x, busy: false, older: page.nextBefore, list: [...page.messages.filter((m) => !ids.has(m.id)), ...x.list] };
      });
      return true;
    } catch (e) {
      this.thread(gid, (x) => ({ ...x, busy: false }));
      throw e;
    }
  }

  // Page back until a message is loaded, so replies and search results can jump to it.
  async reach(gid, id) {
    await this.open(gid);
    const has = () => this.state.threads.get(gid)?.list.some((m) => m.id === id);
    while (!has() && this.state.threads.get(gid)?.older) if (!(await this.loadOlder(gid))) break;
    return has();
  }

  upsert(m) {
    this.thread(m.groupId, (t) => {
      const i = t.list.findIndex((x) => x.id === m.id);
      let list;
      if (i >= 0) list = t.list.map((x, j) => (j === i ? m : x));
      else if (t.older && t.list.length && m.seq < t.list[0].seq) list = t.list;
      else list = [...t.list, m].sort((a, b) => a.seq - b.seq);
      return { ...t, list, pending: t.pending.filter((p) => p.clientId !== m.clientId) };
    });
  }

  // Shows the message at once, then sends it. The clientId makes a retry safe.
  send(gid, body, local = {}) {
    const clientId = newId();
    const item = {
      clientId,
      id: clientId,
      groupId: gid,
      senderId: this.me,
      text: body.text ?? "",
      kind: "text",
      sentAt: new Date().toISOString(),
      reactions: {},
      votes: {},
      state: "sending",
      ...local,
      body: { ...body, clientId },
    };
    this.thread(gid, (t) => ({ ...t, pending: [...t.pending, item] }));
    return this.deliver(gid, item);
  }

  async deliver(gid, item) {
    const mark = (patch) =>
      this.thread(gid, (t) => ({
        ...t,
        pending: t.pending.map((p) => (p.clientId === item.clientId ? { ...p, ...patch } : p)),
      }));
    mark({ state: "sending", error: null });
    try {
      let body = item.body;
      if (item.blob) {
        const up = await this.api.upload(item.blob);
        body = { ...body, mediaId: up.id };
        // A retry after this point reuses the upload.
        item = { ...item, body, blob: null };
        mark({ body, blob: null });
      }
      this.upsert(await this.api.send(gid, body));
      return true;
    } catch (error) {
      mark({ state: "failed", error });
      return false;
    }
  }
  retry(gid, clientId) {
    const item = this.state.threads.get(gid)?.pending.find((p) => p.clientId === clientId);
    if (item) this.deliver(gid, item);
  }
  // After a reconnect, resend what failed only because the server was out of reach.
  retryAll() {
    for (const [gid, t] of this.state.threads)
      for (const p of t.pending) if (p.state === "failed" && !p.error?.status) this.deliver(gid, p);
  }
  discard(gid, clientId) {
    this.thread(gid, (t) => ({ ...t, pending: t.pending.filter((p) => p.clientId !== clientId) }));
  }

  // ---------- Typing ----------

  stopTyping(gid, uid) {
    const people = this.state.typing.get(gid);
    if (!people?.has(uid)) return;
    const next = new Map(people);
    next.delete(uid);
    this.put("typing", gid, next.size ? next : undefined);
  }
  sweepTyping() {
    for (const [gid, people] of this.state.typing)
      for (const [uid, until] of people) if (until < Date.now()) this.stopTyping(gid, uid);
  }
}

export const useChats = (store) => useSyncExternalStore(store.subscribe, store.get);
