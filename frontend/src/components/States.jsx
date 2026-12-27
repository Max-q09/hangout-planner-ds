import { useApp } from "../lib/app.js";
import { explain } from "../lib/errors.js";

export function Loading({ label = "Loading" }) {
  return (
    <div className="state loading" role="status">
      <span className="dots" aria-hidden="true">
        <i />
        <i />
        <i />
      </span>
      <span>{label}</span>
    </div>
  );
}

export function ErrorNote({ error, retry, compact }) {
  const { signOut } = useApp();
  if (!error) return null;
  return (
    <div className={`state error ${compact ? "compact" : ""}`} role="alert">
      <p>{explain(error)}</p>
      {error.code === "unauthorized" ? (
        <button className="btn ghost small" onClick={signOut}>
          Sign in again
        </button>
      ) : (
        retry && (
          <button className="btn ghost small" onClick={retry}>
            Try again
          </button>
        )
      )}
    </div>
  );
}

export function Empty({ title, children, action }) {
  return (
    <div className="state empty">
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

// Renders the first thing that applies: error (with no data yet), loading, or the content.
export function Gate({ load, label, children }) {
  if (load.data === undefined && load.error) return <ErrorNote error={load.error} retry={load.reload} />;
  if (load.data === undefined) return <Loading label={label} />;
  return children(load.data);
}
