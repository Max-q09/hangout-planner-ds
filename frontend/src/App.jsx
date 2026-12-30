import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AppContext, useApp } from "./lib/app.js";
import { makeApi, MODE } from "./api/index.js";
import { go, useRoute } from "./lib/router.js";
import { useLoad } from "./lib/useLoad.js";
import { ChatStore, useChats } from "./lib/store.js";
import { preview } from "./lib/format.js";
import { Icon } from "./components/Icon.jsx";
import { needsVote } from "./components/PlanVote.jsx";
import Signup from "./screens/Signup.jsx";
import ChatList from "./screens/ChatList.jsx";
import Hangouts from "./screens/Hangouts.jsx";
import You from "./screens/You.jsx";
import Chat from "./screens/Chat.jsx";
import ChatInfo from "./screens/ChatInfo.jsx";
import Join from "./screens/Join.jsx";
import PollForm from "./screens/PollForm.jsx";
import PollStatus from "./screens/PollStatus.jsx";
import Results from "./screens/Results.jsx";
import MapView from "./screens/MapView.jsx";
import Itinerary from "./screens/Itinerary.jsx";

const SESSION_KEY = `hangout.session.${MODE}`;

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
function useSetting(key, first) {
  const [value, set] = useState(() => localStorage.getItem(key) ?? first);
  return [value, useCallback((v) => (localStorage.setItem(key, v), set(v)), [key])];
}

// The theme and the visible height, which shrinks when a phone keyboard opens.
function usePage(theme) {
  useEffect(() => {
    const dark = matchMedia("(prefers-color-scheme: dark)");
    const paint = () => {
      const on = theme === "dark" || (theme === "system" && dark.matches);
      document.documentElement.dataset.theme = on ? "dark" : "light";
      document.querySelector('meta[name="theme-color"]')?.setAttribute("content", on ? "#16202a" : "#f2f4f3");
    };
    paint();
    dark.addEventListener("change", paint);
    return () => dark.removeEventListener("change", paint);
  }, [theme]);
  useEffect(() => {
    const view = window.visualViewport;
    if (!view) return;
    const fit = () => {
      document.documentElement.style.setProperty("--app-h", `${view.height}px`);
      if (view.scale === 1) scrollTo(0, 0);
    };
    fit();
    view.addEventListener("resize", fit);
    return () => view.removeEventListener("resize", fit);
  }, []);
}

export default function App() {
  const route = useRoute();
  const [session, setSession] = useState(readSession);
  const token = session?.token;
  const api = useMemo(() => makeApi(token), [token]);
  const map = useLoad(() => api.map(), []);
  const [toast, setToast] = useState(null);
  const toastTimer = useRef();
  const [theme, setTheme] = useSetting("hangout.theme", "system");
  const [alertsOn, setAlertsOn] = useSetting("hangout.alerts", "off");
  usePage(theme);

  const keep = useCallback((s) => {
    sessionStorage.setItem(SESSION_KEY, JSON.stringify(s));
    localStorage.setItem(SESSION_KEY, JSON.stringify(s));
    setSession(s);
  }, []);
  const signIn = useCallback(
    (s) => {
      keep(s);
      // Someone who opened an invite before signing up goes on to the invite.
      if (!location.hash.startsWith("#/join/")) go("/chats", { replace: true });
    },
    [keep],
  );
  const [left, setLeft] = useState(false);
  const signOut = useCallback(() => {
    // Ends this sign-in on the server too. If that fails, this browser still forgets it.
    api.signOut().catch(() => {});
    sessionStorage.removeItem(SESSION_KEY);
    localStorage.removeItem(SESSION_KEY);
    setSession(null);
    setLeft(true);
    go("/", { replace: true });
  }, [api]);
  const setUser = useCallback((user) => keep({ ...session, user: { ...session.user, ...user } }), [keep, session]);
  const notify = useCallback((text) => {
    clearTimeout(toastTimer.current);
    setToast({ text, id: Date.now() });
    toastTimer.current = setTimeout(() => setToast(null), 2600);
  }, []);
  const setAlerts = useCallback(
    async (on) => {
      if (on && (await Notification.requestPermission()) !== "granted") {
        notify("Allow notifications for this site in your browser first.");
        return setAlertsOn("off");
      }
      setAlertsOn(on ? "on" : "off");
    },
    [notify, setAlertsOn],
  );

  const spotsById = useMemo(() => new Map((map.data?.spots ?? []).map((s) => [s.id, s])), [map.data]);
  const nodesById = useMemo(() => new Map((map.data?.nodes ?? []).map((n) => [n.id, n])), [map.data]);

  const live = useRef({});
  live.current = { alerts: alertsOn === "on", spotsById, signOut };
  const me = session?.user.id;
  const store = useMemo(
    () =>
      me &&
      new ChatStore(api, me, {
        onSignedOut: () => setSignedOut(true),
        onMessage: (m) => {
          const chat = store.state.chats.get(m.groupId);
          if (!live.current.alerts || !document.hidden || chat?.muted) return;
          const title = !chat || chat.kind === "direct" ? m.senderName : `${m.senderName} in ${chat.name}`;
          const n = new Notification(title, { body: preview(m, live.current.spotsById), tag: m.groupId });
          n.onclick = () => (window.focus(), go(`/g/${m.groupId}`), n.close());
        },
      }),
    [api, me],
  );
  const [signedOut, setSignedOut] = useState(false);
  useEffect(() => {
    setSignedOut(false);
    return store ? store.start() : undefined;
  }, [store]);

  const value = {
    api, session, signIn, signOut, setUser, notify, map, spotsById, nodesById, store,
    theme, setTheme, alerts: alertsOn === "on", setAlerts,
  };
  return (
    <AppContext.Provider value={value}>
      {store ? <Shell key={me} route={route} signedOut={signedOut} /> : <Signup returning={left} />}
      {MODE === "mock" && <div className="mode-flag">Sample data</div>}
      <div className="toast-slot" aria-live="polite">
        {toast && (
          <div className="toast" key={toast.id}>
            {toast.text}
          </div>
        )}
      </div>
    </AppContext.Provider>
  );
}

const TABS = [
  ["chats", "Chats", "chat"],
  ["hangouts", "Hangouts", "route"],
  ["you", "You", "user"],
];

// One pane on a phone. On a wide window the list stays on the left beside whatever is open.
function Shell({ route, signedOut }) {
  const { store, session, signOut } = useApp();
  const { chats, polls, asks } = useChats(store);
  const [a, b, c] = route.parts;
  const tabbed = TABS.some(([key]) => key === a);
  const [tab, setTab] = useState(tabbed ? a : "chats");
  useEffect(() => {
    if (tabbed) setTab(a);
  }, [tabbed, a]);

  const unread = [...chats.values()].filter((x) => x.unread && !x.muted && !x.archived).length;
  const toAnswer = [...polls.values()].filter((p) => p.status === "open" && p.pendingIds.includes(session.user.id)).length;
  const toVote = [...polls.values()].filter((p) => needsVote(p, session.user.id)).length;
  const invited = asks.filter((x) => x.toId === session.user.id).length;
  const badge = { chats: unread + invited, hangouts: toAnswer + toVote };
  useEffect(() => {
    document.title = unread ? `(${unread}) Hangout` : "Hangout";
  }, [unread]);

  let detail = null;
  if (a === "g" && b) detail = c === "info" ? <ChatInfo key={b} gid={b} /> : <Chat key={b} gid={b} focus={route.query.get("at")} />;
  else if (a === "join" && b) detail = <Join code={b} />;
  else if (a === "p" && b) {
    if (c === "answer") detail = <PollForm key={b} pid={b} />;
    else if (c === "results") detail = <Results key={b} pid={b} />;
    else if (c === "map") detail = <MapView key={b} pid={b} spot={route.query.get("spot")} />;
    else if (c === "plan") detail = <Itinerary key={b} pid={b} />;
    else detail = <PollStatus key={b} pid={b} />;
  }
  const at = tabbed ? a : tab;

  return (
    <div className={`shell ${detail ? "has-detail" : ""}`}>
      <aside className="side">
        {at === "hangouts" ? <Hangouts /> : at === "you" ? <You /> : <ChatList current={a === "g" ? b : null} />}
        <nav className="tabs" aria-label="Main">
          {TABS.map(([key, label, icon]) => (
            <button key={key} className={at === key ? "on" : ""} aria-current={at === key ? "page" : undefined} onClick={() => (detail && innerWidth >= 900 ? setTab(key) : go(`/${key}`))}>
              <span>
                <Icon name={icon} />
                {badge[key] > 0 && <b className="count">{badge[key]}</b>}
              </span>
              {label}
            </button>
          ))}
        </nav>
      </aside>
      <section className="pane" key={route.path.startsWith("/g/") ? b : route.path}>
        {detail ?? (
          <div className="blank">
            <h2>Pick a chat to start</h2>
            <p>Talk it over, then tap Plan to find a time and a place that's fair for everyone to reach.</p>
          </div>
        )}
      </section>
      {signedOut && (
        <div className="signed-out" role="alertdialog" aria-label="Signed out">
          <p>You've been signed out. Sign in again to carry on.</p>
          <button className="btn primary" onClick={signOut}>
            Sign in again
          </button>
        </div>
      )}
    </div>
  );
}
