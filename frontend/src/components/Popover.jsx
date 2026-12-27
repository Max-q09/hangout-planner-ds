import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Icon } from "./Icon.jsx";

// A menu that opens where the person pressed and stays inside the window.
export function Popover({ at, onClose, label, children }) {
  const ref = useRef();
  const [pos, setPos] = useState(null);
  const close = useRef(onClose);
  close.current = onClose;

  useLayoutEffect(() => {
    if (!at) return setPos(null);
    const { offsetWidth: w, offsetHeight: h } = ref.current;
    setPos({
      left: Math.max(8, Math.min(at.x, innerWidth - w - 8)),
      top: Math.max(8, Math.min(at.y, innerHeight - h - 8)),
    });
  }, [at]);

  useEffect(() => {
    if (!at) return;
    const before = document.activeElement;
    ref.current?.querySelector("button")?.focus({ preventScroll: true });
    const key = (e) => {
      if (e.key === "Escape") close.current();
      const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const items = [...ref.current.querySelectorAll("button")];
      items.at((items.indexOf(document.activeElement) + step) % items.length)?.focus();
    };
    addEventListener("keydown", key);
    return () => {
      removeEventListener("keydown", key);
      before?.focus?.({ preventScroll: true });
    };
  }, [at]);

  if (!at) return null;
  return createPortal(
    <div className="popover-root" onContextMenu={(e) => e.preventDefault()}>
      <div className="popover-scrim" onPointerDown={() => close.current()} />
      <div className="popover" role="menu" aria-label={label} ref={ref} style={pos ?? { visibility: "hidden" }}>
        {children}
      </div>
    </div>,
    document.body,
  );
}

export function MenuItem({ icon, danger, onClick, children }) {
  return (
    <button role="menuitem" className={`menu-item ${danger ? "danger" : ""}`} onClick={onClick}>
      <Icon name={icon} size={19} />
      <span>{children}</span>
    </button>
  );
}

// Opens a menu on right-click, or on a long press with a finger.
export function usePress(open) {
  const timer = useRef();
  const start = useRef(null);
  const fired = useRef(false);
  const cancel = () => clearTimeout(timer.current);
  useEffect(() => cancel, []);
  return {
    onContextMenu: (e) => {
      e.preventDefault();
      if (!fired.current) open({ x: e.clientX, y: e.clientY });
    },
    onPointerDown: (e) => {
      fired.current = false;
      if (e.pointerType === "mouse") return;
      const at = (start.current = { x: e.clientX, y: e.clientY });
      timer.current = setTimeout(() => {
        fired.current = true;
        navigator.vibrate?.(10);
        open(at);
      }, 450);
    },
    onPointerMove: (e) => {
      if (start.current && Math.hypot(e.clientX - start.current.x, e.clientY - start.current.y) > 10) cancel();
    },
    onPointerUp: cancel,
    onPointerCancel: cancel,
    onClickCapture: (e) => {
      if (!fired.current) return;
      fired.current = false;
      e.preventDefault();
      e.stopPropagation();
    },
  };
}
