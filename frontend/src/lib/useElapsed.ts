import { useCallback, useEffect, useRef } from "react";

/** Milliseconds since the component mounted (undefined before the first effect runs). */
export function useElapsed() {
  const started = useRef<number | null>(null);
  useEffect(() => {
    started.current = Date.now();
  }, []);
  return useCallback(() => (started.current === null ? undefined : Date.now() - started.current), []);
}
