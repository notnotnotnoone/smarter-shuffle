import { useEffect, useRef } from "react";
import { CameraControls } from "@react-three/drei";
import { trackPosition } from "../lib/orbit";
import { useGalaxy } from "./galaxyContext";

interface Props {
  /** Bumped on every system click so clicking the same system again re-flies. */
  focus: { systemId: number; nonce: number } | null;
  follow: boolean;
  followTrackId: string | null;
}

/** Orbit/zoom/pan camera; flies to a clicked system, or to the now-playing song's system when following. */
/** How far the camera sits from a system it flies to: close enough to read its songs. */
export const flyDistance = (size: number) => 2.5 + size * 2.3;

export function CameraRig({ focus, follow, followTrackId }: Props) {
  const ref = useRef<CameraControls>(null);
  const { systems, tracks, time, reducedMotion } = useGalaxy();

  const flyToPoint = (x: number, y: number, z: number, size: number) => {
    const c = ref.current;
    if (!c) return;
    const d = flyDistance(size);
    void c.setLookAt(x + d * 0.35, y + d * 0.45, z + d, x, y, z, !reducedMotion);
  };

  useEffect(() => {
    if (!focus) return;
    const sys = systems.get(focus.systemId);
    if (sys) flyToPoint(sys.x, sys.y, sys.z, sys.size);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus]);

  useEffect(() => {
    if (!follow || !followTrackId) return;
    const track = tracks.get(followTrackId);
    if (!track) return;
    const sys = systems.get(track.system_id);
    const [x, y, z] = trackPosition(track, systems, time.current);
    flyToPoint(sys ? (sys.x + x) / 2 : x, sys ? (sys.y + y) / 2 : y, sys ? (sys.z + z) / 2 : z, sys?.size ?? 3);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [follow, followTrackId]);

  return <CameraControls ref={ref} makeDefault minDistance={2} maxDistance={140} smoothTime={0.6} />;
}
