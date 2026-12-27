import { useState } from "react";
import { useApp } from "../lib/app.js";
import { useLoad } from "../lib/useLoad.js";
import { explain } from "../lib/errors.js";
import { Avatar } from "../components/Avatar.jsx";
import { CityMap } from "../components/CityMap.jsx";
import { Icon } from "../components/Icon.jsx";
import { Toggle } from "../components/Pickers.jsx";
import { phoneUrl } from "../components/Qr.jsx";
import { Sheet } from "../components/Sheet.jsx";
import { Empty, Gate } from "../components/States.jsx";
import { MessageHits } from "./ChatList.jsx";
import { PhotoButton } from "./ChatInfo.jsx";
import { PhoneLink, SignInForm } from "./Signup.jsx";

const THEMES = [
  ["system", "Match device"],
  ["light", "Light"],
  ["dark", "Dark"],
];

export default function You() {
  const { api, session, setUser, signIn, signOut, notify, map, nodesById, theme, setTheme, alerts, setAlerts } = useApp();
  const user = session.user;
  const [sheet, setSheet] = useState(null);
  const [about, setAbout] = useState(user.about ?? "");
  const [home, setHome] = useState(user.homeNodeId);
  const url = phoneUrl();
  const area = nodesById.get(user.homeNodeId)?.area;

  async function change(changes, done) {
    try {
      setUser(await api.editMe(changes));
      notify(done);
      setSheet(null);
    } catch (e) {
      notify(explain(e));
    }
  }
  const Row = ({ icon, label, value, to }) => (
    <button className="setting" onClick={() => setSheet(to)}>
      <Icon name={icon} />
      <span>
        <strong>{label}</strong>
        {value && <small>{value}</small>}
      </span>
    </button>
  );

  return (
    <div className="screen list-screen">
      <header className="bar">
        <div className="bar-title">
          <h1>You</h1>
        </div>
      </header>
      <main className="body">
        <section className="info-head">
          <PhotoButton label="Change your photo" onPhoto={(photoId) => change({ photoId }, "Photo changed")}>
            <Avatar id={user.id} name={user.username} photoId={user.photoId} size={96} />
          </PhotoButton>
          <h2>{user.username}</h2>
        </section>
        <div className="settings">
          <Row icon="edit" label="About" value={user.about || "Add a line your friends will see"} to="about" />
          <Row icon="place" label="Home" value={area ? `Near ${area}. Your routes start here.` : "Your routes start here"} to="home" />
          <Row icon="star" label="Starred messages" to="starred" />
          {url && <Row icon="qr" label="Open on a phone" value="Scan a code to use the app on another device" to="phone" />}
          <Row icon="user" label="Account" value="Sign out, or switch user" to="account" />
        </div>
        <section>
          <h3>Appearance</h3>
          <div className="chips small" role="group" aria-label="Appearance">
            {THEMES.map(([key, label]) => (
              <button key={key} className={`chip ${theme === key ? "on" : ""}`} aria-pressed={theme === key} onClick={() => setTheme(key)}>
                {label}
              </button>
            ))}
          </div>
        </section>
        {/* Browsers only offer notifications on https or localhost, so phones won't see this. */}
        {window.isSecureContext && "Notification" in window && (
          <Toggle on={alerts} onChange={setAlerts}>
            Notify me about new messages
          </Toggle>
        )}
      </main>

      <Sheet open={sheet === "about"} onClose={() => setSheet(null)} title="About you">
        <form
          className="sheet-form"
          onSubmit={(e) => {
            e.preventDefault();
            change({ about: about.trim() }, "Saved");
          }}
        >
          <input value={about} onChange={(e) => setAbout(e.target.value)} maxLength={140} aria-label="About" placeholder="e.g. Free most evenings" />
          <button className="btn primary wide">Save</button>
        </form>
      </Sheet>
      <Sheet open={sheet === "home"} onClose={() => setSheet(null)} title="Your home">
        <div className="sheet-form">
          <Gate load={map} label="Loading the map">
            {(data) => (
              <div className="map-frame">
                <CityMap map={data} pick selected={home} onPick={setHome} />
              </div>
            )}
          </Gate>
          <p className="muted">{nodesById.get(home)?.area ? `Near ${nodesById.get(home).area}.` : "Tap a ring near where you live."} Polls you've already answered keep the old one.</p>
          <button className="btn primary wide" disabled={home === user.homeNodeId} onClick={() => change({ homeNodeId: home }, "Home changed")}>
            Save home
          </button>
        </div>
      </Sheet>
      <Sheet open={sheet === "starred"} onClose={() => setSheet(null)} title="Starred messages">
        {sheet === "starred" && <Starred onGo={() => setSheet(null)} />}
      </Sheet>
      <Sheet open={sheet === "phone"} onClose={() => setSheet(null)} title="Open on a phone">
        {url && <PhoneLink url={url} />}
      </Sheet>
      <Sheet open={sheet === "account"} onClose={() => setSheet(null)} title="Account">
        <div className="sheet-form">
          <p className="muted">Signed in as {user.username}. Use the same username and password on any device.</p>
          <button className="btn ghost wide" onClick={() => setSheet("switch")}>
            Sign in as someone else in this tab
          </button>
          <button className="btn danger wide" onClick={signOut}>
            Sign out
          </button>
        </div>
      </Sheet>
      <Sheet open={sheet === "switch"} onClose={() => setSheet(null)} title="Sign in as someone else">
        {sheet === "switch" && <SignInForm onDone={signIn} />}
      </Sheet>
    </div>
  );
}

function Starred({ onGo }) {
  const { api } = useApp();
  const load = useLoad(() => api.starred(), [api]);
  return (
    <Gate load={load} label="Loading">
      {(list) =>
        list.length ? (
          <div className="starred" onClick={onGo}>
            <MessageHits list={list} />
          </div>
        ) : (
          <Empty title="Nothing starred">Star a message from its menu to find it here later.</Empty>
        )
      }
    </Gate>
  );
}
