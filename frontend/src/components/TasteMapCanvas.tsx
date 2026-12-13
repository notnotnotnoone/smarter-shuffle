import React, { useEffect, useRef, useState } from "react";
import {
  findNearestSphere,
  resamplePolyline,
  screenToWorld,
  worldRadiusToScreen,
  worldToScreen,
  type Viewport,
} from "../lib/geometry";
import type {
  CandidateReceipt,
  FlightPathState,
  Point2D,
  RewardEvent,
  TrackNode,
  VibeSphere,
} from "../types/atlas";

export interface PulseEffect {
  id: string;
  x: number;
  y: number;
  kind: RewardEvent["kind"];
  startedAt: number;
}

interface TasteMapCanvasProps {
  tracks: TrackNode[];
  spheres: VibeSphere[];
  magnet: Point2D;
  rocchioPull: Point2D | null;
  flightPath: FlightPathState;
  candidates: CandidateReceipt[];
  activePulse: PulseEffect | null;
  drawMode: boolean;
  steps: number;
  onCommitPath: (rawPoints: Point2D[], waypoints: Point2D[]) => void;
}

export const TasteMapCanvas: React.FC<TasteMapCanvasProps> = ({
  tracks,
  spheres,
  magnet,
  rocchioPull,
  flightPath,
  candidates,
  activePulse,
  drawMode,
  steps,
  onCommitPath,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const [size, setSize] = useState({ width: 1200, height: 800 });
  const [vp, setVp] = useState<{ panX: number; panY: number; zoom: number }>({
    panX: 0,
    panY: 0,
    zoom: 1,
  });
  const [hoveredSphere, setHoveredSphere] = useState<VibeSphere | null>(null);
  const [hoveredTrack, setHoveredTrack] = useState<TrackNode | null>(null);
  const [cursorScreen, setCursorScreen] = useState<Point2D | null>(null);

  const dragModeRef = useRef<"none" | "pan" | "draw">("none");
  const lastPointerRef = useRef<Point2D>({ x: 0, y: 0 });
  const draftPathRef = useRef<Point2D[]>([]);
  const animMagnetRef = useRef<Point2D>({ ...magnet });

  const latestPropsRef = useRef({
    tracks,
    spheres,
    magnet,
    rocchioPull,
    flightPath,
    candidates,
    activePulse,
    drawMode,
    steps,
    vp,
    size,
    hoveredSphere,
    hoveredTrack,
  });
  latestPropsRef.current = {
    tracks,
    spheres,
    magnet,
    rocchioPull,
    flightPath,
    candidates,
    activePulse,
    drawMode,
    steps,
    vp,
    size,
    hoveredSphere,
    hoveredTrack,
  };

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (rect && rect.width > 0 && rect.height > 0) {
        setSize({ width: rect.width, height: rect.height });
      }
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    let raf = 0;

    const render = () => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const {
        tracks: curTracks,
        spheres: curSpheres,
        magnet: curMagnet,
        rocchioPull: curRocchio,
        flightPath: curPath,
        candidates: curCands,
        activePulse: curPulse,
        vp: curVp,
        size: curSize,
        hoveredSphere: curHoverSphere,
        hoveredTrack: curHoverTrack,
      } = latestPropsRef.current;

      const dpr = window.devicePixelRatio || 1;
      const targetW = Math.round(curSize.width * dpr);
      const targetH = Math.round(curSize.height * dpr);
      if (canvas.width !== targetW || canvas.height !== targetH) {
        canvas.width = targetW;
        canvas.height = targetH;
      }

      ctx.save();
      ctx.scale(dpr, dpr);

      const viewport: Viewport = {
        width: curSize.width,
        height: curSize.height,
        panX: curVp.panX,
        panY: curVp.panY,
        zoom: curVp.zoom,
      };

      // Smoothly lerp animated magnet
      animMagnetRef.current.x += (curMagnet.x - animMagnetRef.current.x) * 0.14;
      animMagnetRef.current.y += (curMagnet.y - animMagnetRef.current.y) * 0.14;
      const magW = animMagnetRef.current;

      // 1. Matte warm chalk background
      ctx.fillStyle = "#F4F3EE";
      ctx.fillRect(0, 0, curSize.width, curSize.height);

      // 2. Dot-matrix coordinate grid
      const origin = worldToScreen({ x: 0, y: 0 }, viewport);
      const stepWorld = 0.25;
      const stepPx = Math.max(24, worldRadiusToScreen(stepWorld, viewport));
      const startX = ((origin.x % stepPx) + stepPx) % stepPx;
      const startY = ((origin.y % stepPx) + stepPx) % stepPx;

      ctx.fillStyle = "#D4D2C9";
      for (let x = startX; x < curSize.width; x += stepPx) {
        for (let y = startY; y < curSize.height; y += stepPx) {
          ctx.fillRect(x - 0.75, y - 0.75, 1.5, 1.5);
        }
      }

      // Faint hairline cross-axes
      ctx.strokeStyle = "rgba(20, 20, 19, 0.08)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, origin.y);
      ctx.lineTo(curSize.width, origin.y);
      ctx.moveTo(origin.x, 0);
      ctx.lineTo(origin.x, curSize.height);
      ctx.stroke();

      // Axis coordinate ticks
      ctx.fillStyle = "#9A978E";
      ctx.font = '10px "JetBrains Mono", monospace';
      for (const tick of [-1, -0.5, 0.5, 1]) {
        const px = worldToScreen({ x: tick, y: 0 }, viewport);
        const py = worldToScreen({ x: 0, y: tick }, viewport);
        ctx.fillText(tick > 0 ? `+${tick.toFixed(1)}` : tick.toFixed(1), px.x + 4, origin.y - 5);
        ctx.fillText(tick > 0 ? `+${tick.toFixed(1)}` : tick.toFixed(1), origin.x + 5, py.y + 3);
      }

      // Empty state
      if (curTracks.length === 0) {
        ctx.strokeStyle = "#141413";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(origin.x - 16, origin.y);
        ctx.lineTo(origin.x + 16, origin.y);
        ctx.moveTo(origin.x, origin.y - 16);
        ctx.lineTo(origin.x, origin.y + 16);
        ctx.stroke();
        ctx.fillStyle = "#6B6962";
        ctx.font = '600 12px "JetBrains Mono", monospace';
        ctx.textAlign = "center";
        ctx.fillText("[NO VECTORS YET — PRESS START IN ENGINE]", origin.x, origin.y + 34);
        ctx.textAlign = "left";
        ctx.restore();
        raf = requestAnimationFrame(render);
        return;
      }

      // 3. Abstract Vibe-Spheres (flat low-opacity wash + dashed orbital rim)
      for (const sphere of curSpheres) {
        const center = worldToScreen({ x: sphere.cx, y: sphere.cy }, viewport);
        const r = Math.max(22, worldRadiusToScreen(sphere.radius, viewport));
        const isHover = curHoverSphere?.id === sphere.id;

        ctx.save();
        ctx.fillStyle = sphere.tint;
        ctx.globalAlpha = isHover ? 0.34 : 0.18;
        ctx.beginPath();
        ctx.arc(center.x, center.y, r, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        ctx.save();
        ctx.strokeStyle = isHover ? "#141413" : "rgba(20, 20, 19, 0.24)";
        ctx.lineWidth = isHover ? 1.5 : 1;
        ctx.setLineDash(isHover ? [] : [4, 4]);
        ctx.beginPath();
        ctx.arc(center.x, center.y, r, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();

        // Subtle abstract sphere index marker
        ctx.fillStyle = isHover ? "#141413" : "#9A978E";
        ctx.font = '600 10px "JetBrains Mono", monospace';
        ctx.fillText(
          `[S${String(sphere.id + 1).padStart(2, "0")} · ${sphere.track_count}]`,
          center.x - r * 0.45,
          center.y - r - 6,
        );
      }

      // 4. Track markers (crisp miniature × marks)
      for (const t of curTracks) {
        const pt = worldToScreen({ x: t.x, y: t.y }, viewport);
        const inHoverSphere = curHoverSphere?.id === t.sphere_id;
        const isHoverTrack = curHoverTrack?.id === t.id;
        const arm = isHoverTrack ? 4.5 : inHoverSphere ? 3.2 : 2.5;

        ctx.strokeStyle = isHoverTrack
          ? "#FF5500"
          : inHoverSphere
            ? "#141413"
            : "rgba(20, 20, 19, 0.42)";
        ctx.lineWidth = isHoverTrack ? 1.8 : 1.1;
        ctx.beginPath();
        ctx.moveTo(pt.x - arm, pt.y - arm);
        ctx.lineTo(pt.x + arm, pt.y + arm);
        ctx.moveTo(pt.x + arm, pt.y - arm);
        ctx.lineTo(pt.x - arm, pt.y + arm);
        ctx.stroke();
      }

      // 5. Committed or Draft Flight Path
      const drawCurve = (pts: Point2D[], isDraft: boolean) => {
        if (pts.length < 2) return;
        ctx.save();
        ctx.strokeStyle = isDraft ? "rgba(255, 85, 0, 0.65)" : "#FF5500";
        ctx.lineWidth = isDraft ? 2 : 2.25;
        ctx.setLineDash(isDraft ? [5, 4] : []);
        ctx.beginPath();
        const p0 = worldToScreen(pts[0], viewport);
        ctx.moveTo(p0.x, p0.y);
        for (let i = 1; i < pts.length - 1; i++) {
          const curr = worldToScreen(pts[i], viewport);
          const next = worldToScreen(pts[i + 1], viewport);
          ctx.quadraticCurveTo(curr.x, curr.y, (curr.x + next.x) / 2, (curr.y + next.y) / 2);
        }
        const last = worldToScreen(pts[pts.length - 1], viewport);
        ctx.lineTo(last.x, last.y);
        ctx.stroke();
        ctx.restore();
      };

      if (curPath.active && curPath.raw_points.length >= 2) {
        drawCurve(curPath.raw_points, false);
        // Waypoint pips
        curPath.waypoints.forEach((wp, idx) => {
          const p = worldToScreen(wp, viewport);
          const isCurrent = idx === curPath.step_idx;
          const isPast = idx < curPath.step_idx;

          ctx.save();
          ctx.fillStyle = isCurrent ? "#FF5500" : isPast ? "#D0CEC5" : "#FAF9F5";
          ctx.strokeStyle = isPast ? "#9A978E" : "#FF5500";
          ctx.lineWidth = isCurrent ? 2 : 1.4;
          ctx.beginPath();
          ctx.arc(p.x, p.y, isCurrent ? 5.5 : 4, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = isPast ? "#9A978E" : "#141413";
          ctx.font = '600 9px "JetBrains Mono", monospace';
          ctx.fillText(String(idx + 1).padStart(2, "0"), p.x + 8, p.y + 3);
          ctx.restore();
        });
      }

      if (draftPathRef.current.length >= 2) {
        drawCurve(draftPathRef.current, true);
      }

      // 6. Candidate Radar rays & hollow + crosshairs
      const magS = worldToScreen(magW, viewport);
      for (const c of curCands) {
        const cp = worldToScreen({ x: c.x, y: c.y }, viewport);
        ctx.save();
        ctx.strokeStyle = c.chosen ? "rgba(255, 85, 0, 0.75)" : "rgba(20, 20, 19, 0.22)";
        ctx.lineWidth = c.chosen ? 1.3 : 1;
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(magS.x, magS.y);
        ctx.lineTo(cp.x, cp.y);
        ctx.stroke();
        ctx.restore();

        // Crosshair marker
        const arm = c.chosen ? 7 : 5;
        ctx.strokeStyle = c.chosen ? "#FF5500" : "#141413";
        ctx.lineWidth = c.chosen ? 2 : 1.2;
        ctx.beginPath();
        ctx.moveTo(cp.x - arm, cp.y);
        ctx.lineTo(cp.x + arm, cp.y);
        ctx.moveTo(cp.x, cp.y - arm);
        ctx.lineTo(cp.x, cp.y + arm);
        ctx.stroke();

        if (c.chosen) {
          ctx.fillStyle = "#FF5500";
          ctx.font = '700 10px "JetBrains Mono", monospace';
          ctx.fillText(
            c.wildcard ? `[WILD · ${c.title.slice(0, 18)}]` : `[NEXT · ${c.title.slice(0, 18)}]`,
            cp.x + 10,
            cp.y - 6,
          );
        }
      }

      // 7. Elastic Leash & Live Rocchio Force Vectors
      if (curPath.active && curPath.waypoints[curPath.step_idx]) {
        const wpS = worldToScreen(curPath.waypoints[curPath.step_idx], viewport);
        ctx.save();
        ctx.strokeStyle = "#FF5500";
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(magS.x, magS.y);
        ctx.lineTo(wpS.x, wpS.y);
        ctx.stroke();
        const midX = (magS.x + wpS.x) / 2;
        const midY = (magS.y + wpS.y) / 2;
        ctx.fillStyle = "#FF5500";
        ctx.font = '600 9px "JetBrains Mono", monospace';
        ctx.fillText("70%", midX + 5, midY - 4);
        ctx.restore();
      }

      if (curRocchio) {
        const rocS = worldToScreen(curRocchio, viewport);
        ctx.save();
        ctx.strokeStyle = "#0D9488";
        ctx.lineWidth = 1.4;
        ctx.setLineDash([2, 3]);
        ctx.beginPath();
        ctx.moveTo(magS.x, magS.y);
        ctx.lineTo(rocS.x, rocS.y);
        ctx.stroke();
        const midX = (magS.x + rocS.x) / 2;
        const midY = (magS.y + rocS.y) / 2;
        ctx.fillStyle = "#0D9488";
        ctx.font = '600 9px "JetBrains Mono", monospace';
        ctx.fillText("30%", midX + 5, midY + 10);
        ctx.restore();
      }

      // 8. Shockwave / Pulse Ring on +2.5 Like or -2.5 Nuclear Dislike
      if (curPulse) {
        const age = (performance.now() - curPulse.startedAt) / 1000;
        if (age < 1.5) {
          const t = age / 1.5;
          const pS = worldToScreen({ x: curPulse.x, y: curPulse.y }, viewport);
          const color = curPulse.kind === "nuclear" ? "#DC2626" : "#0D9488";
          ctx.save();
          ctx.strokeStyle = color;
          ctx.globalAlpha = Math.max(0, 1 - t);
          ctx.lineWidth = curPulse.kind === "nuclear" ? 2.5 : 1.8;
          ctx.beginPath();
          ctx.arc(pS.x, pS.y, 12 + t * 95, 0, Math.PI * 2);
          ctx.stroke();
          if (curPulse.kind === "nuclear") {
            ctx.setLineDash([4, 4]);
            ctx.beginPath();
            ctx.arc(pS.x, pS.y, 6 + t * 55, 0, Math.PI * 2);
            ctx.stroke();
          }
          ctx.restore();
        }
      }

      // 9. Live Taste Magnet (◎)
      ctx.save();
      ctx.strokeStyle = "#FF5500";
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 11, 0, Math.PI * 2);
      ctx.stroke();

      ctx.fillStyle = "#FF5500";
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 3.5, 0, Math.PI * 2);
      ctx.fill();

      // Hairline crosshair on magnet
      ctx.strokeStyle = "rgba(255, 85, 0, 0.55)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(magS.x - 18, magS.y);
      ctx.lineTo(magS.x - 13, magS.y);
      ctx.moveTo(magS.x + 13, magS.y);
      ctx.lineTo(magS.x + 18, magS.y);
      ctx.moveTo(magS.x, magS.y - 18);
      ctx.lineTo(magS.x, magS.y - 13);
      ctx.moveTo(magS.x, magS.y + 13);
      ctx.lineTo(magS.x, magS.y + 18);
      ctx.stroke();

      ctx.fillStyle = "#141413";
      ctx.font = '700 10px "JetBrains Mono", monospace';
      ctx.fillText(
        `MAGNET [${magW.x.toFixed(2)}, ${magW.y.toFixed(2)}]`,
        magS.x + 16,
        magS.y - 12,
      );
      ctx.restore();

      ctx.restore();
      raf = requestAnimationFrame(render);
    };

    raf = requestAnimationFrame(render);
    return () => cancelAnimationFrame(raf);
  }, []);

  const getViewport = (): Viewport => ({
    width: size.width,
    height: size.height,
    panX: vp.panX,
    panY: vp.panY,
    zoom: vp.zoom,
  });

  const handlePointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const sx = e.clientX - rect.left;
    const sy = e.clientY - rect.top;
    lastPointerRef.current = { x: sx, y: sy };
    e.currentTarget.setPointerCapture(e.pointerId);

    if (drawMode || e.shiftKey) {
      dragModeRef.current = "draw";
      const w = screenToWorld({ x: sx, y: sy }, getViewport());
      draftPathRef.current = [w];
    } else {
      dragModeRef.current = "pan";
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const sx = e.clientX - rect.left;
    const sy = e.clientY - rect.top;
    setCursorScreen({ x: sx, y: sy });

    if (dragModeRef.current === "pan") {
      const dx = sx - lastPointerRef.current.x;
      const dy = sy - lastPointerRef.current.y;
      lastPointerRef.current = { x: sx, y: sy };
      setVp((prev) => ({ ...prev, panX: prev.panX + dx, panY: prev.panY + dy }));
      return;
    }

    const w = screenToWorld({ x: sx, y: sy }, getViewport());
    if (dragModeRef.current === "draw") {
      const pts = draftPathRef.current;
      const prev = pts[pts.length - 1];
      if (!prev || Math.hypot(w.x - prev.x, w.y - prev.y) > 0.025) {
        pts.push(w);
      }
      return;
    }

    // Hover hit-testing
    const sphere = findNearestSphere(w, spheres);
    setHoveredSphere(sphere);

    let closest: TrackNode | null = null;
    let bestD = 0.06 / vp.zoom;
    for (const t of tracks) {
      const d = Math.hypot(w.x - t.x, w.y - t.y);
      if (d < bestD) {
        bestD = d;
        closest = t;
      }
    }
    setHoveredTrack(closest);
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (dragModeRef.current === "draw") {
      const pts = draftPathRef.current;
      if (pts.length >= 2) {
        const waypoints = resamplePolyline(pts, steps);
        onCommitPath([...pts], waypoints);
      }
      draftPathRef.current = [];
    }
    dragModeRef.current = "none";
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
  };

  const handleWheel = (e: React.WheelEvent<HTMLCanvasElement>) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    setVp((prev) => ({
      ...prev,
      zoom: Math.max(0.55, Math.min(3.5, prev.zoom * factor)),
    }));
  };

  const handleDoubleClick = () => {
    setVp({ panX: 0, panY: 0, zoom: 1 });
  };

  return (
    <div
      ref={containerRef}
      style={{
        position: "relative",
        width: "100%",
        height: "100%",
        cursor: drawMode ? "crosshair" : "grab",
        userSelect: "none",
      }}
    >
      <canvas
        ref={canvasRef}
        style={{ display: "block", width: "100%", height: "100%" }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerLeave={() => {
          setHoveredSphere(null);
          setHoveredTrack(null);
          setCursorScreen(null);
        }}
        onWheel={handleWheel}
        onDoubleClick={handleDoubleClick}
      />

      {/* Hover Tooltip for Track or Abstract Vibe-Sphere */}
      {cursorScreen && (hoveredTrack || hoveredSphere) && dragModeRef.current === "none" && (
        <div
          className="te-panel"
          style={{
            position: "absolute",
            left: Math.min(size.width - 250, cursorScreen.x + 16),
            top: Math.min(size.height - 150, cursorScreen.y + 16),
            width: 232,
            padding: "8px 10px",
            pointerEvents: "none",
            zIndex: 20,
          }}
        >
          {hoveredTrack ? (
            <div>
              <div style={{ fontSize: 10, color: "var(--signal-orange)", fontWeight: 700 }}>
                × TRACK NODE
              </div>
              <div style={{ fontWeight: 700, marginTop: 2 }}>{hoveredTrack.title}</div>
              <div style={{ color: "var(--ink-secondary)", fontSize: 11 }}>
                {hoveredTrack.artist}
              </div>
              <div style={{ color: "var(--ink-muted)", fontSize: 10, marginTop: 4 }}>
                COORD [{hoveredTrack.x.toFixed(2)}, {hoveredTrack.y.toFixed(2)}]
              </div>
            </div>
          ) : hoveredSphere ? (
            <div>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  fontSize: 10,
                  color: "var(--ink-secondary)",
                  marginBottom: 4,
                }}
              >
                <span>SPHERE S{String(hoveredSphere.id + 1).padStart(2, "0")}</span>
                <span>{hoveredSphere.track_count} TRACKS</span>
              </div>
              {hoveredSphere.top_tracks.slice(0, 4).map((t) => (
                <div
                  key={t.id}
                  style={{
                    fontSize: 11,
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    padding: "1px 0",
                  }}
                >
                  <span style={{ color: "var(--signal-orange)" }}>×</span> {t.title}{" "}
                  <span style={{ color: "var(--ink-muted)" }}>— {t.artist}</span>
                </div>
              ))}
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
};
