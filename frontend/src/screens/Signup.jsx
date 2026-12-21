import { useState } from "react";
import { useApp } from "../App.jsx";
import { makeApi } from "../api/index.js";
import { CityMap } from "../components/CityMap.jsx";
import { Sheet } from "../components/Sheet.jsx";
import { ErrorNote, Gate } from "../components/States.jsx";
import { LAN_URLS, Qr, phoneUrl } from "../components/Qr.jsx";

export default function Signup() {
  const { api, map, nodesById, signIn } = useApp();
  const [name, setName] = useState("");
  const [home, setHome] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [tokenOpen, setTokenOpen] = useState(false);
  const [phoneOpen, setPhoneOpen] = useState(false);

  const validName = /^[A-Za-z0-9_]{1,32}$/.test(name);
  const area = home != null ? nodesById.get(home)?.area : null;
  const url = phoneUrl();

  async function submit(e) {
    e.preventDefault();
    if (!validName || home == null) return;
    setBusy(true);
    setError(null);
    try {
      const { token, ...user } = await api.signup(name.trim(), home);
      signIn({ token, user });
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <form className="screen welcome" onSubmit={submit}>
      <header className="welcome-head">
        <img src="/icon.svg" alt="" width="40" height="40" />
        <h1>Hangout</h1>
        <p>Answer one poll with your friends and get a spot that's fair for everyone to reach.</p>
      </header>

      <main className="body">
        <label className="field">
          <span>Username</span>
          <input
            value={name}
            onChange={(e) => setName(e.target.value.replace(/\s/g, ""))}
            placeholder="e.g. diya_k"
            autoComplete="off"
            autoCapitalize="off"
            spellCheck="false"
            maxLength={32}
          />
          <small>Friends add you to groups with this. Letters, numbers and underscores.</small>
        </label>

        <div className="field">
          <span>Home</span>
          <Gate load={map} label="Loading the map">
            {(data) => (
              <div className="map-frame">
                <CityMap map={data} pick selected={home} onPick={setHome} />
              </div>
            )}
          </Gate>
          <small className={area ? "picked" : ""}>
            {area ? `Home set near ${area}.` : "Tap a ring near where you live. Routes start here."}
          </small>
        </div>

        <ErrorNote error={error} compact />

        <div className="quiet-links">
          <button type="button" className="link" onClick={() => setTokenOpen(true)}>
            Sign in with a token
          </button>
          {url && (
            <button type="button" className="link desktop-only" onClick={() => setPhoneOpen(true)}>
              Open on a phone
            </button>
          )}
        </div>
      </main>

      <footer className="dock">
        <button className="btn primary wide" disabled={!validName || home == null || busy}>
          {busy ? "Creating account…" : "Create account"}
        </button>
      </footer>

      <TokenSheet open={tokenOpen} onClose={() => setTokenOpen(false)} onDone={signIn} />
      <Sheet open={phoneOpen} onClose={() => setPhoneOpen(false)} title="Open on a phone">
        {url && <PhoneLink url={url} />}
      </Sheet>
    </form>
  );
}

export function PhoneLink({ url }) {
  return (
    <div className="phone-link">
      <Qr url={url} />
      <p>
        Scan with the phone's camera. It needs to be on the same Wi-Fi or hotspot as this laptop.
      </p>
      <code>{url}</code>
      {LAN_URLS.length > 1 && url === LAN_URLS[0] && (
        <p className="small-print">If that doesn't open, try {LAN_URLS.slice(1).join(" or ")}.</p>
      )}
    </div>
  );
}

export function TokenSheet({ open, onClose, onDone }) {
  const [token, setToken] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    e.stopPropagation();
    setBusy(true);
    setError(null);
    try {
      const user = await makeApi(token.trim()).me();
      onDone({ token: token.trim(), user });
    } catch (err) {
      setError(
        err.status === 401
          ? Object.assign(new Error("This planner doesn't recognise that token."), { status: 422 })
          : err,
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <Sheet open={open} onClose={onClose} title="Sign in with a token">
      <form className="sheet-form" onSubmit={submit}>
        <label className="field">
          <span>Token</span>
          <textarea
            value={token}
            onChange={(e) => setToken(e.target.value)}
            rows={3}
            autoCapitalize="off"
            spellCheck="false"
          />
          <small>The seed script prints one token for each sample user.</small>
        </label>
        <ErrorNote error={error} compact />
        <button className="btn primary wide" disabled={!token.trim() || busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </Sheet>
  );
}
