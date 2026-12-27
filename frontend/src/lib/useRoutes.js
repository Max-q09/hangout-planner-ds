import { useEffect, useState } from "react";
import { useApp } from "../lib/app.js";

// Routes between two map nodes never change for a city, so every screen shares one cache.
const cache = new Map();
const listeners = new Set();
const key = (a, b) => `${a}-${b}`;

// Fetches the route for each [from, to] node pair once and returns a lookup:
// route(from, to) is the /routes answer, or null until it arrives.
export function useRoutes(pairs) {
  const { api } = useApp();
  const [, bump] = useState(0);
  const wanted = pairs.map(([a, b]) => key(a, b)).join(",");

  useEffect(() => {
    const redraw = () => bump((n) => n + 1);
    listeners.add(redraw);
    return () => listeners.delete(redraw);
  }, []);

  useEffect(() => {
    for (const [a, b] of pairs) {
      if (a == null || b == null || cache.has(key(a, b))) continue;
      cache.set(key(a, b), null);
      api
        .route(a, b)
        .then((r) => {
          cache.set(key(a, b), r);
          listeners.forEach((fn) => fn());
        })
        .catch(() => cache.delete(key(a, b)));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wanted, api]);

  return (a, b) => cache.get(key(a, b)) ?? null;
}
