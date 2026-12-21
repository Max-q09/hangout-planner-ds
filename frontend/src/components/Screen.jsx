import { go } from "../lib/router.js";
import { Icon } from "./Icon.jsx";

export function Screen({ title, sub, back, onTitle, actions, children, dock, className = "" }) {
  const heading = (
    <>
      <h1>{title}</h1>
      {sub && <p>{sub}</p>}
    </>
  );
  return (
    <div className={`screen ${className}`}>
      <header className="bar">
        {back && (
          <button className="icon-btn" onClick={() => go(back)} aria-label="Back">
            <Icon name="back" />
          </button>
        )}
        {onTitle ? (
          <button className="bar-title as-button" onClick={onTitle}>
            {heading}
          </button>
        ) : (
          <div className="bar-title">{heading}</div>
        )}
        {actions && <div className="bar-actions">{actions}</div>}
      </header>
      <main className="body">{children}</main>
      {dock && <footer className="dock">{dock}</footer>}
    </div>
  );
}
