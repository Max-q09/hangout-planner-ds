import { useRef, useState } from "react";
import { useApp } from "../lib/app.js";
import { CityMap } from "../components/CityMap.jsx";
import { Sheet } from "../components/Sheet.jsx";
import { ErrorNote, Gate } from "../components/States.jsx";
import { explain } from "../lib/errors.js";
import { LAN_URLS, ONLINE, Qr, phoneUrl } from "../components/Qr.jsx";

const MIN_PASSWORD = 8;

export default function Signup({ returning }) {
  const { signIn } = useApp();
  const [mode, setMode] = useState(returning ? "in" : "up");
  const [phoneOpen, setPhoneOpen] = useState(false);
  const url = phoneUrl();
  const Form = mode === "up" ? SignUpForm : SignInForm;

  return (
    <div className="screen welcome">
      <header className="welcome-head">
        <img src="/icon.svg" alt="" width="40" height="40" />
        <h1>Hangout</h1>
        <p>Chat with your friends, and settle when and where to meet without leaving the conversation.</p>
      </header>
      <div className="chips welcome-modes" role="group" aria-label="New or returning">
        {[["up", "Sign up"], ["in", "Sign in"]].map(([key, label]) => (
          <button key={key} type="button" className={`chip ${mode === key ? "on" : ""}`} aria-pressed={mode === key} onClick={() => setMode(key)}>
            {label}
          </button>
        ))}
      </div>
      <Form onDone={signIn} docked>
        {url && (
          <div className="quiet-links desktop-only">
            <button type="button" className="link" onClick={() => setPhoneOpen(true)}>
              Open on a phone
            </button>
          </div>
        )}
      </Form>
      <Sheet open={phoneOpen} onClose={() => setPhoneOpen(false)} title="Open on a phone">
        {url && <PhoneLink url={url} />}
      </Sheet>
    </div>
  );
}

// Sends the form, and keeps what went wrong until the next try.
function useSubmit(send, onDone) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  async function submit(e) {
    e.preventDefault();
    e.stopPropagation();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const { token, ...user } = await send();
      onDone({ token, user });
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }
  return { busy, error, setError, submit };
}

function SignUpForm({ onDone, children }) {
  const { api, map, nodesById } = useApp();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [home, setHome] = useState(null);
  const nameBox = useRef();
  const { busy, error, setError, submit } = useSubmit(async () => {
    try {
      return await api.signup(name, password, home);
    } catch (err) {
      if (err.code === "duplicate_username") nameBox.current?.focus();
      throw err;
    }
  }, onDone);
  const taken = error?.code === "duplicate_username";
  const area = home != null ? nodesById.get(home)?.area : null;
  const ready = /^[A-Za-z0-9_]{1,32}$/.test(name) && password.length >= MIN_PASSWORD && home != null;

  return (
    <form className="welcome-form" onSubmit={submit}>
      <main className="body">
        <Username
          value={name}
          box={nameBox}
          onChange={(v) => {
            setName(v);
            if (taken) setError(null);
          }}
          problem={taken && explain(error)}
          hint="Friends add you to groups with this. Letters, numbers and underscores."
        />
        <Password value={password} onChange={setPassword} fresh hint={`At least ${MIN_PASSWORD} characters. It can't be reset, so save it somewhere.`} />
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
        {!taken && <ErrorNote error={error} compact />}
        {children}
      </main>
      <footer className="dock">
        <button className="btn primary wide" disabled={!ready || busy}>
          {busy ? "Creating account…" : "Create account"}
        </button>
      </footer>
    </form>
  );
}

// On the welcome screen, and in a sheet for switching user.
export function SignInForm({ onDone, docked, children }) {
  const { api } = useApp();
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const { busy, error, submit } = useSubmit(() => api.signIn(name, password), onDone);
  const button = (
    <button className="btn primary wide" disabled={!name || !password || busy}>
      {busy ? "Signing in…" : "Sign in"}
    </button>
  );
  const fields = (
    <>
      <Username value={name} onChange={setName} />
      <Password value={password} onChange={setPassword} />
      <ErrorNote error={error} compact />
      {children}
    </>
  );
  return docked ? (
    <form className="welcome-form" onSubmit={submit}>
      <main className="body">{fields}</main>
      <footer className="dock">{button}</footer>
    </form>
  ) : (
    <form className="sheet-form" onSubmit={submit}>
      {fields}
      {button}
    </form>
  );
}

function Username({ value, onChange, box, hint, problem }) {
  return (
    <label className="field">
      <span>Username</span>
      <input
        ref={box}
        name="username"
        value={value}
        onChange={(e) => onChange(e.target.value.replace(/\s/g, ""))}
        autoComplete="username"
        autoCapitalize="off"
        spellCheck="false"
        maxLength={32}
        aria-invalid={problem ? true : undefined}
      />
      {problem ? (
        <small className="problem" role="alert">
          {problem}
        </small>
      ) : (
        hint && <small>{hint}</small>
      )}
    </label>
  );
}

function Password({ value, onChange, fresh, hint }) {
  const [shown, setShown] = useState(false);
  return (
    <div className="field">
      <label htmlFor="password">Password</label>
      <div className="password">
        <input
          id="password"
          name="password"
          type={shown ? "text" : "password"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          autoComplete={fresh ? "new-password" : "current-password"}
          autoCapitalize="off"
          spellCheck="false"
          maxLength={128}
        />
        <button type="button" className="link" aria-label={shown ? "Hide password" : "Show password"} onClick={() => setShown(!shown)}>
          {shown ? "Hide" : "Show"}
        </button>
      </div>
      {hint && <small>{hint}</small>}
    </div>
  );
}

export function PhoneLink({ url }) {
  return (
    <div className="phone-link">
      <Qr url={url} />
      <p>
        Scan with the phone's camera.{!ONLINE && " It needs to be on the same Wi-Fi or hotspot as this laptop."}
      </p>
      <code>{url}</code>
      {LAN_URLS.length > 1 && url === LAN_URLS[0] && (
        <p className="small-print">If that doesn't open, try {LAN_URLS.slice(1).join(" or ")}.</p>
      )}
    </div>
  );
}
