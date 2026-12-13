import { createContext, useContext, type MutableRefObject } from "react";
import type { GalaxySystem, GalaxyTrack } from "../types/galaxy";

export interface GalaxyIndex {
  tracks: Map<string, GalaxyTrack>;
  systems: Map<number, GalaxySystem>;
  /** Simulation seconds; stops advancing while the scene is frozen. */
  time: MutableRefObject<number>;
  reducedMotion: boolean;
}

export const GalaxyContext = createContext<GalaxyIndex | null>(null);

export function useGalaxy(): GalaxyIndex {
  const ctx = useContext(GalaxyContext);
  if (!ctx) throw new Error("useGalaxy outside GalaxyScene");
  return ctx;
}
