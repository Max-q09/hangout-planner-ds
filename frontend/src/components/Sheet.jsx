import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Icon } from "./Icon.jsx";

// Bottom sheet. It slides up from the dock, and slides back down before unmounting.
export function Sheet({ open, onClose, title, children }) {
  const [shown, setShown] = useState(open);
  const [leaving, setLeaving] = useState(false);
  const panel = useRef();

  useEffect(() => {
    if (open) {
      setShown(true);
      setLeaving(false);
    } else if (shown) {
      setLeaving(true);
      const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
      const t = setTimeout(() => setShown(false), reduce ? 0 : 220);
      return () => clearTimeout(t);
    }
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!open) return;
    const before = document.activeElement;
    const key = (e) => e.key === "Escape" && onClose();
    addEventListener("keydown", key);
    requestAnimationFrame(() => panel.current?.querySelector("input, textarea, button:not(.icon-btn)")?.focus());
    return () => {
      removeEventListener("keydown", key);
      before?.focus?.();
    };
  }, [open, onClose]);

  if (!shown) return null;
  return createPortal(
    <div className={`sheet-root ${leaving ? "leaving" : ""}`}>
      <div className="sheet-scrim" onClick={onClose} />
      <section className="sheet" role="dialog" aria-modal="true" aria-label={title} ref={panel}>
        <header className="sheet-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            <Icon name="close" />
          </button>
        </header>
        {children}
      </section>
    </div>,
    document.body,
  );
}
