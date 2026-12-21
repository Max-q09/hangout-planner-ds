import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { makeApi, MODE } from "./api/index.js";
import { go, useRoute } from "./lib/router.js";
import { useLoad } from "./lib/useLoad.js";
import Signup from "./screens/Signup.jsx";
import Groups from "./screens/Groups.jsx";
import Chat from "./screens/Chat.jsx";
import PollForm from "./screens/PollForm.jsx";
import PollStatus from "./screens/PollStatus.jsx";
import Results from "./screens/Results.jsx";
import MapView from "./screens/MapView.jsx";
import Itinerary from "./screens/Itinerary.jsx";

const SESSION_KEY = `hangout.session.${MODE}`;
const Ctx = createContext(null);
export const useApp = () => useContext(Ctx);

// Each tab keeps its own sign-in in sessionStorage, so two tabs can be two people.
// localStorage holds the latest sign-in, so a new tab or a reopened phone browser starts signed in.
function readSession() {
  try {
    const own = sessionStorage.getItem(SESSION_KEY);
    if (own) return JSON.parse(own);
    const last = localStorage.getItem(SESSION_KEY);
    if (last) sessionStorage.setItem(SESSION_KEY, last);
    return JSON.parse(last);
  } catch {
    return null;
  }
}

// How deep a screen sits, so moving deeper slides in from the right and going back from the left.
const DEPTH = { welcome: 0, groups: 1, g: 2, answer: 3, status: 3, results: 4, map: 5, plan: 5 };

function resolve(route, session) {
  const [a, b, c] = route.parts;
  if (!session) return { key: "welcome", el: <Signup /> };
  if (a === "g" && b) return { key: "g", el: <Chat gid={b} /> };
  if (a === "p" && b) {
    if (c === "answer") return { key: "answer", el: <PollForm pid={b} /> };
    if (c === "results") return { key: "results", el: <Results pid={b} /> };
    if (c === "map") return { key: "map", el: <MapView pid={b} spot={route.query.get("spot")} /> };
    if (c === "plan") return { key: "plan", el: <Itinerary pid={b} /> };
    return { key: "status", el: <PollStatus pid={b} /> };
  }
  return { key: "groups", el: <Groups /> };
}

export default function App() {
  const route = useRoute();
  const [session, setSession] = useState(readSession);
  const api = useMemo(() => makeApi(session?.token), [session?.token]);
  const guest = useMemo(() => makeApi(), []);
  const map = useLoad(() => guest.map(), [guest]);
  const [toast, setToast] = useState(null);
  const toastTimer = useRef();

  const signIn = useCallback((s) => {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(s));
    localStorage.setItem(SESSION_KEY, JSON.stringify(s));
    setSession(s);
    go("/", { replace: true });
  }, []);
  const signOut = useCallback(() => {
    sessionStorage.removeItem(SESSION_KEY);
    localStorage.removeItem(SESSION_KEY);
    setSession(null);
    go("/", { replace: true });
  }, []);
  const notify = useCallback((text) => {
    clearTimeout(toastTimer.current);
    setToast({ text, id: Date.now() });
    toastTimer.current = setTimeout(() => setToast(null), 2600);
  }, []);

  const spotsById = useMemo(() => {
    const m = new Map();
    for (const s of map.data?.spots ?? []) m.set(s.id, s);
    return m;
  }, [map.data]);
  const nodesById = useMemo(() => {
    const m = new Map();
    for (const n of map.data?.nodes ?? []) m.set(n.id, n);
    return m;
  }, [map.data]);

  const screen = resolve(route, session);
  const depth = DEPTH[screen.key] ?? 1;
  const last = useRef(depth);
  const dir = depth > last.current ? "forward" : depth < last.current ? "back" : "same";
  useEffect(() => {
    last.current = depth;
  }, [depth]);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [route.path]);

  const value = { api, session, signIn, signOut, notify, map, spotsById, nodesById };
  return (
    <Ctx.Provider value={value}>
      <div className="shell">
        <div className={`stage enter-${dir}`} key={route.path}>
          {screen.el}
        </div>
        {MODE === "mock" && <div className="mode-flag">Sample data</div>}
        <div className="toast-slot" aria-live="polite">
          {toast && (
            <div className="toast" key={toast.id}>
              {toast.text}
            </div>
          )}
        </div>
      </div>
    </Ctx.Provider>
  );
}
