// Drop-in Vite client. Pass an absolute base URL and one user's private token.
// A JS Number represents these integers exactly. Ordinary bitwise shifts do not.
export function encodeSlots(indices) {
  let mask = 0n;
  for (const i of indices) {
    if (!Number.isInteger(i) || i < 0 || i >= 48) throw new RangeError("Expected slot 0..47");
    mask |= 1n << BigInt(i);
  }
  return Number(mask);
}

export function decodeSlots(mask) {
  if (!Number.isSafeInteger(mask) || mask < 0 || mask >= 2 ** 48) throw new RangeError("Invalid slot mask");
  return Array.from({ length: 48 }, (_, i) => i).filter(i => BigInt(mask) & (1n << BigInt(i)));
}

export function slotTime(i) {
  if (!Number.isInteger(i) || i < 0 || i > 48) throw new RangeError("Expected boundary 0..48");
  return String(Math.floor(i / 2)).padStart(2, "0") + (i % 2 ? ":30" : ":00");
}

export function plannerApi(base = "http://127.0.0.1:8000", token = "") {
  const id = encodeURIComponent;
  async function call(path, method = "GET", body, signal) {
    const headers = {};
    if (token) headers.Authorization = "Bearer " + token;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const r = await fetch(base.replace(/\/$/, "") + path, { method, headers, signal, body: JSON.stringify(body) });
    if (r.status === 204) return;
    const payload = await r.json();
    if (!r.ok) {
      const e = new Error(payload.error?.message || r.statusText);
      e.status = r.status;
      e.code = payload.error?.code;
      throw e;
    }
    return payload;
  }
  return {
    map: () => call("/map"),
    route: (a,b) => call("/routes?from=" + id(a) + "&to=" + id(b)),
    spots: tag => call("/spots" + (tag ? "?tag=" + id(tag) : "")),
    signup: (username,password,homeNodeId) => call("/users","POST",{username,password,homeNodeId}),
    signIn: (username,password) => call("/sessions","POST",{username,password}),
    signOut: () => call("/sessions","DELETE"),
    me: () => call("/users/me"),
    groups: () => call("/groups"),
    group: g => call("/groups/" + id(g)),
    create: name => call("/groups","POST",{name}),
    leave: g => call("/groups/" + id(g) + "/members/me","DELETE"),
    // message is a string, or the full body described in docs/W2-API.md.
    send: (g,message) => call("/groups/" + id(g) + "/messages","POST",typeof message === "string" ? {text: message} : message),
    messages: (g,before) => call("/groups/" + id(g) + "/messages" + (before ? "?before=" + id(before) : "")),
    watchChat(g,onPage,onError = console.error) {
      const ctrl = new AbortController();
      let timer;
      async function tick() {
        try {
          const page = await call("/groups/" + id(g) + "/messages","GET",undefined,ctrl.signal);
          if (!ctrl.signal.aborted) onPage(page);
        } catch (error) {
          if (!ctrl.signal.aborted) onError(error);
          if ([401,403,404].includes(error.status)) return;
        }
        if (!ctrl.signal.aborted) timer = setTimeout(tick,3000);
      }
      tick();
      return () => { clearTimeout(timer); ctrl.abort(); };
    },
    polls: g => call("/groups/" + id(g) + "/polls"),
    start: (g,days) => call("/groups/" + id(g) + "/polls","POST",Array.isArray(days) ? {dates: days} : {date: days}),
    status: p => call("/polls/" + id(p)),
    respond: (p,answer) => call("/polls/" + id(p) + "/responses","POST",answer),
    close: (p,withoutPending = false) => call("/polls/" + id(p) + "/close","POST",{withoutPending}),
    reopen: p => call("/polls/" + id(p) + "/reopen","POST"),
    cancel: p => call("/polls/" + id(p) + "/cancel","POST"),
    votePlan: (p,option) => call("/polls/" + id(p) + "/vote","PUT",{option}),
    finalize: (p,option = null) => call("/polls/" + id(p) + "/finalize","POST",{option}),
    rsvp: (p,status) => call("/polls/" + id(p) + "/rsvp","PUT",{status}),
    hangouts: () => call("/hangouts"),
    results: p => call("/polls/" + id(p) + "/recommendations"),
    itinerary: p => call("/polls/" + id(p) + "/itinerary"),
    edit: (p,ops) => call("/polls/" + id(p) + "/itinerary","PATCH",{ops}),
    people: q => call("/users?q=" + id(q)),
    editMe: changes => call("/users/me","PATCH",changes),
    commonGroups: u => call("/users/" + id(u) + "/common-groups"),
    asks: () => call("/asks"),
    ask: (username,groupId = null) => call("/asks","POST",{username,groupId}),
    acceptAsk: a => call("/asks/" + id(a) + "/accept","POST"),
    declineAsk: a => call("/asks/" + id(a),"DELETE"),
    editGroup: (g,changes) => call("/groups/" + id(g),"PATCH",changes),
    removeMember: (g,u) => call("/groups/" + id(g) + "/members/" + id(u),"DELETE"),
    setAdmin: (g,u,admin) => call("/groups/" + id(g) + "/admins/" + id(u),"PUT",{admin}),
    invite: (g,reset = false) => call("/groups/" + id(g) + "/invite" + (reset ? "?reset=true" : ""),"POST"),
    invitation: code => call("/invites/" + id(code)),
    join: code => call("/invites/" + id(code),"POST"),
    prefs: (g,changes) => call("/groups/" + id(g) + "/prefs","PATCH",changes),
    read: (g,messageId = null) => call("/groups/" + id(g) + "/read","POST",{messageId}),
    clear: g => call("/groups/" + id(g) + "/clear","POST"),
    typing: g => call("/groups/" + id(g) + "/typing","POST"),
    editMessage: (g,m,text) => call("/groups/" + id(g) + "/messages/" + id(m),"PATCH",{text}),
    deleteMessage: (g,m,everyone) => call("/groups/" + id(g) + "/messages/" + id(m) + (everyone ? "?everyone=true" : ""),"DELETE"),
    react: (g,m,emoji) => call("/groups/" + id(g) + "/messages/" + id(m) + "/reaction","PUT",{emoji}),
    star: (g,m,starred) => call("/groups/" + id(g) + "/messages/" + id(m) + "/star","PUT",{starred}),
    vote: (g,m,options) => call("/groups/" + id(g) + "/messages/" + id(m) + "/vote","PUT",{options}),
    search: q => call("/search?q=" + id(q)),
    starred: () => call("/search?starred=true"),
    gallery: g => call("/groups/" + id(g) + "/media"),
    async upload(blob) {
      const r = await fetch(base.replace(/\/$/, "") + "/media",{method:"POST",headers:{Authorization:"Bearer " + token},body:blob});
      const payload = await r.json();
      if (!r.ok) throw Object.assign(new Error(payload.error?.message || r.statusText),{status:r.status,code:payload.error?.code});
      return payload;
    },
    async media(m) {
      const r = await fetch(base.replace(/\/$/, "") + "/media/" + id(m),{headers:{Authorization:"Bearer " + token}});
      if (!r.ok) throw Object.assign(new Error("File not found"),{status:r.status});
      return r.blob();
    },
    // Live updates. Reconnects on its own until the returned function is called. After every
    // (re)connection a "ready" event arrives: reload whatever is on screen at that point.
    connect(onEvent,onStatus = () => {}) {
      let stopped = false, ctrl, wake, delay = 1000;
      const retry = () => { delay = 1000; wake?.(); };
      async function run() {
        while (!stopped) {
          ctrl = new AbortController();
          let quiet;
          // The server speaks at least every 15 seconds, so 40 silent seconds is a dead link.
          const beat = () => { clearTimeout(quiet); quiet = setTimeout(() => ctrl.abort(),40000); };
          try {
            onStatus("connecting");
            beat();
            const r = await fetch(base.replace(/\/$/, "") + "/events",{headers:{Authorization:"Bearer " + token},signal:ctrl.signal});
            if (r.status === 401) { stopped = true; clearTimeout(quiet); return onStatus("signedout"); }
            if (!r.ok) throw new Error("HTTP " + r.status);
            const reader = r.body.getReader(), decoder = new TextDecoder();
            let buffer = "";
            for (;;) {
              const {done,value} = await reader.read();
              if (done) break;
              beat();
              buffer += decoder.decode(value,{stream:true});
              const lines = buffer.split("\n");
              buffer = lines.pop();
              for (const line of lines) {
                if (stopped || !line.startsWith("data: ")) continue;
                const event = JSON.parse(line.slice(6));
                if (event.type === "ready") { delay = 1000; onStatus("live"); }
                onEvent(event);
              }
            }
          } catch { /* fall through and try again */ }
          clearTimeout(quiet);
          if (stopped) return;
          onStatus("offline");
          await new Promise(resolve => { wake = resolve; setTimeout(resolve,delay); });
          delay = Math.min(delay * 2,10000);
        }
      }
      run();
      const visible = () => { if (!document.hidden) retry(); };
      globalThis.addEventListener?.("online",retry);
      globalThis.document?.addEventListener("visibilitychange",visible);
      return () => {
        stopped = true;
        ctrl?.abort();
        wake?.();
        globalThis.removeEventListener?.("online",retry);
        globalThis.document?.removeEventListener("visibilitychange",visible);
      };
    },
  };
}
