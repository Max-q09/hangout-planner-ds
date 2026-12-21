import { useCallback, useEffect, useRef, useState } from "react";

// Fetch on mount, and optionally again `every` ms after each request finishes.
// Stops repeating on 401/403/404, where retrying cannot help.
export function useLoad(fetcher, deps, { every = 0, enabled = true } = {}) {
  const [state, setState] = useState({ data: undefined, error: null, loading: true });
  const fn = useRef(fetcher);
  fn.current = fetcher;
  const [tick, setTick] = useState(0);

  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    let timer;
    async function run() {
      try {
        const data = await fn.current();
        if (alive) setState({ data, error: null, loading: false });
      } catch (error) {
        if (alive) setState((s) => ({ ...s, error, loading: false }));
        if ([401, 403, 404].includes(error.status)) return;
      }
      if (alive && every) timer = setTimeout(run, every);
    }
    run();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick, every, enabled]);

  const reload = useCallback(() => setTick((t) => t + 1), []);
  const setData = useCallback(
    (d) => setState((s) => ({ ...s, data: typeof d === "function" ? d(s.data) : d })),
    [],
  );
  return { ...state, reload, setData };
}
