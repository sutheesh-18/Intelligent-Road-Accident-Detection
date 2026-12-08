import { useCallback, useEffect, useRef, useState } from "react";

export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn); fnRef.current = fn;
  const seq = useRef(0);
  const run = useCallback(async (silent = false) => {
    const id = ++seq.current;
    if (!silent) setLoading(true);
    try { const d = await fnRef.current(); if (id === seq.current) { setData(d); setError(null); } }
    catch (e) { if (id === seq.current) setError(e instanceof Error ? e.message : String(e)); }
    finally { if (id === seq.current) setLoading(false); }
  }, []);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { run(); }, deps);
  return { data, error, loading, reload: run, setData };
}

/** Calls `cb` every `ms` while `active` is true. */
export function usePolling(cb: () => void, ms: number, active = true) {
  const ref = useRef(cb); ref.current = cb;
  useEffect(() => {
    if (!active) return;
    const id = setInterval(() => ref.current(), ms);
    return () => clearInterval(id);
  }, [ms, active]);
}
