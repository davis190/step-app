import { useEffect, useState } from "react";
import { api } from "./api";

const cache = new Map<string, unknown>();

/** GET with a per-session cache. While a new path loads, the previous data stays (no layout jump). */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(path ? (cache.get(path) as T) ?? null : null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    if (!path) return;
    let live = true;
    if (cache.has(path)) setData(cache.get(path) as T);
    setLoading(true);
    api<T>(path)
      .then((d) => { cache.set(path, d); if (live) { setData(d); setError(null); } })
      .catch((e) => live && setError(e.message))
      .finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [path]);
  return { data, error, loading };
}
