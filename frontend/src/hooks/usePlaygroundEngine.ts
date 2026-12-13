import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { generateMockGalaxy } from "../lib/mockGalaxy";

import { initialView, reduce, type EngineView } from "../lib/engineView";
import { createMockEngine, DEMO_SCRIPT, type MockAction } from "../lib/mockEngine";

export type MockSize = "normal" | "large" | "empty";

const LOOP_MS = DEMO_SCRIPT[DEMO_SCRIPT.length - 1].atMs + 5000;

/** Mock galaxy + mock engine + reducer: the playground's whole data source. */
export function usePlaygroundEngine(size: MockSize) {
  const galaxy = useMemo(() => generateMockGalaxy({ seed: 7, size }), [size]);
  const engine = useMemo(() => createMockEngine(galaxy, 11), [galaxy]);
  const [view, setView] = useState<EngineView>(() => initialView(galaxy));
  const viewRef = useRef(view);
  const [autoplay, setAutoplay] = useState(false);

  // a new dataset (or a rebuild) starts from a fresh view
  const reset = useCallback(() => {
    const v = initialView(galaxy);
    viewRef.current = v;
    setView(v);
  }, [galaxy]);
  useEffect(reset, [reset]);

  const run = useCallback(
    (a: MockAction) => {
      let v = viewRef.current;
      for (const msg of engine.run(a, v)) v = reduce(v, msg, performance.now());
      viewRef.current = v;
      setView(v);
    },
    [engine],
  );

  // Demo autoplay walks DEMO_SCRIPT on timers and loops until switched off.
  useEffect(() => {
    if (!autoplay) return;
    const timers: number[] = [];
    const schedule = (offset: number) => {
      for (const step of DEMO_SCRIPT) timers.push(window.setTimeout(() => run(step.action), offset + step.atMs));
      timers.push(window.setTimeout(() => schedule(0), offset + LOOP_MS));
    };
    schedule(0);
    return () => timers.forEach((t) => window.clearTimeout(t));
  }, [autoplay, run]);

  return { view, run, rebuild: reset, autoplay, setAutoplay };
}
