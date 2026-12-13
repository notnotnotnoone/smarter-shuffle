import { useEffect, useRef, type RefObject } from "react";
import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import { trackPosition } from "../lib/orbit";
import { starRadius } from "./Systems";
import { flyDistance } from "./CameraRig";
import { useGalaxy } from "./galaxyContext";
import type { GalaxySystem, GalaxyTrack } from "../types/galaxy";

/** Zoomed in = pointed at a system from within CameraRig flies to when you click it (×1.6). */
const zoomRange = (size: number) => flyDistance(size) * 1.6;
/** Only the songs nearest the camera get names, so a zoomed system stays readable. */
const MAX_PLANET_LABELS = 12;
const RERANK_MS = 300;

const FWD = new THREE.Vector3();
const P = new THREE.Vector3();

interface Props {
  layer: RefObject<HTMLDivElement | null>;
  systems: GalaxySystem[];
  planetsBySystem: Map<number, GalaxyTrack[]>;
  nowPlayingId: string | null;
}

type Want = { key: string; kind: "star" | "planet" | "live"; track: GalaxyTrack; sys?: GalaxySystem };

function makeEl(w: Want): HTMLDivElement {
  const el = document.createElement("div");
  el.className = w.kind === "star" ? "star-label" : w.kind === "live" ? "planet-label planet-label--live" : "planet-label";
  const title = document.createElement("div");
  if (w.kind === "star") title.className = "star-label__title";
  title.textContent = w.track.title;
  el.appendChild(title);
  if (w.kind === "star") {
    const artist = document.createElement("div");
    artist.className = "star-label__artist";
    artist.textContent = w.track.artist;
    el.appendChild(artist);
  }
  return el;
}

/**
 * Songs at a glance, drawn as plain DOM text over the canvas: every star is named, the system you are
 * zoomed into names its nearest songs, and the now-playing song is always named.
 */
export function Labels({ layer, systems, planetsBySystem, nowPlayingId }: Props) {
  const { tracks, systems: sysMap, time } = useGalaxy();
  const els = useRef(new Map<string, HTMLDivElement>());
  const zoomed = useRef<number | null>(null);
  const nearest = useRef<GalaxyTrack[]>([]);
  const lastRank = useRef(0);

  // drop every label when the galaxy changes or the scene unmounts
  useEffect(() => {
    const map = els.current;
    return () => {
      map.forEach((el) => el.remove());
      map.clear();
    };
  }, [systems]);

  useFrame(({ camera, size }) => {
    const root = layer.current;
    if (!root) return;

    // which system is the camera pointed at?
    camera.getWorldDirection(FWD);
    const c = camera.position;
    let best: number | null = null;
    let bestOff = Infinity;
    for (const s of systems) {
      const dx = s.x - c.x;
      const dy = s.y - c.y;
      const dz = s.z - c.z;
      const along = dx * FWD.x + dy * FWD.y + dz * FWD.z;
      if (along <= 0 || along > zoomRange(s.size)) continue;
      const off = Math.sqrt(Math.max(0, dx * dx + dy * dy + dz * dz - along * along)) / s.size;
      if (off < 1.5 && off < bestOff) [best, bestOff] = [s.id, off];
    }

    // re-rank the zoomed system's songs by distance to the camera a few times a second
    const now = performance.now();
    if (best !== zoomed.current || now - lastRank.current > RERANK_MS) {
      zoomed.current = best;
      lastRank.current = now;
      const planets = best === null ? [] : planetsBySystem.get(best) ?? [];
      nearest.current = planets
        .map((p) => {
          const [x, y, z] = trackPosition(p, sysMap, time.current);
          return { p, d: (x - c.x) ** 2 + (y - c.y) ** 2 + (z - c.z) ** 2 };
        })
        .sort((a, b) => a.d - b.d)
        .slice(0, MAX_PLANET_LABELS)
        .map((x) => x.p);
    }

    const want: Want[] = [];
    for (const s of systems) {
      const star = tracks.get(s.star_track_id);
      if (star) want.push({ key: `s-${s.id}`, kind: "star", track: star, sys: s });
    }
    for (const p of nearest.current) if (p.id !== nowPlayingId) want.push({ key: `p-${p.id}`, kind: "planet", track: p });
    const np = nowPlayingId ? tracks.get(nowPlayingId) : undefined;
    if (np && np.role !== "star") want.push({ key: `l-${np.id}`, kind: "live", track: np });

    // sync DOM nodes with what should be shown
    const keep = new Set(want.map((w) => w.key));
    els.current.forEach((el, key) => {
      if (!keep.has(key)) {
        el.remove();
        els.current.delete(key);
      }
    });
    // stars and the live song always show; a planet name hides if it would sit on another label
    const placed: Array<[number, number, number]> = [];
    const clashes = (x: number, y: number, w: number) => placed.some(([px, py, pw]) => Math.abs(py - y) < 13 && x < px + pw && px < x + w);
    want.sort((a, b) => (a.kind === "planet" ? 1 : 0) - (b.kind === "planet" ? 1 : 0));
    for (const w of want) {
      let el = els.current.get(w.key);
      if (!el) {
        el = makeEl(w);
        root.appendChild(el);
        els.current.set(w.key, el);
      }
      if (w.kind === "star") {
        el.classList.toggle("is-zoomed", w.sys!.id === best);
        P.set(w.sys!.x, w.sys!.y - starRadius(w.sys!) - 0.15, w.sys!.z);
      } else {
        const [x, y, z] = trackPosition(w.track, sysMap, time.current);
        P.set(x, y, z);
      }
      P.project(camera);
      if (P.z > 1 || P.z < -1) {
        el.style.display = "none";
        continue;
      }
      const sx = ((P.x + 1) / 2) * size.width;
      const sy = ((1 - P.y) / 2) * size.height;
      const width = w.kind === "star" ? 140 : 110;
      const left = w.kind === "star" ? sx - width / 2 : sx + 8;
      if (w.kind === "planet" && clashes(left, sy, width)) {
        el.style.display = "none";
        continue;
      }
      placed.push([left, w.kind === "star" ? sy + 8 : sy, width]);
      el.style.display = "";
      el.style.transform = `translate(${sx.toFixed(1)}px, ${sy.toFixed(1)}px)`;
    }
  });

  return null;
}
