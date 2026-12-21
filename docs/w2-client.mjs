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
    signup: (username,homeNodeId) => call("/users","POST",{username,homeNodeId}),
    me: () => call("/users/me"),
    groups: () => call("/groups"),
    group: g => call("/groups/" + id(g)),
    create: name => call("/groups","POST",{name}),
    add: (g,username) => call("/groups/" + id(g) + "/members","POST",{username}),
    leave: g => call("/groups/" + id(g) + "/members/me","DELETE"),
    send: (g,text) => call("/groups/" + id(g) + "/messages","POST",{text}),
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
    close: p => call("/polls/" + id(p) + "/close","POST"),
    results: p => call("/polls/" + id(p) + "/recommendations"),
    itinerary: p => call("/polls/" + id(p) + "/itinerary"),
    edit: (p,ops) => call("/polls/" + id(p) + "/itinerary","PATCH",{ops}),
  };
}
