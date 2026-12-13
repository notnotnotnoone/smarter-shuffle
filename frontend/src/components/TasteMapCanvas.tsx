import React, { useEffect, useRef, useState } from "react";
import {
  findNearestSphere,
  resamplePolyline,
  screenToWorld,
  worldRadiusToScreen,
  worldToScreen,
  type Viewport,
} from "../lib/geometry";
import { hexToRgb, WaterColorField, type FieldSource } from "../lib/waterField";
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
  const waterRef = useRef<WaterColorField>(new WaterColorField());
  const lastPulseIdRef = useRef<string | null>(null);

  const [size, setSize] = useState({ width: 1200, height: 800 });
  const [vp, setVp] = useState<{ panX: number; panY: number; zoom: number }>({
    panX: -70,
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

  // Trigger a physical water shockwave whenever +2.5 LIKE or -2.5 NUCLEAR fires
  useEffect(() => {
    if (!activePulse || activePulse.id === lastPulseIdRef.current) return;
    lastPulseIdRef.current = activePulse.id;
    const viewport: Viewport = {
      width: size.width,
      height: size.height,
      panX: vp.panX,
      panY: vp.panY,
      zoom: vp.zoom,
    };
    const p = worldToScreen({ x: activePulse.x, y: activePulse.y }, viewport);
    waterRef.current.splash(
      p.x,
      p.y,
      activePulse.kind === "nuclear" ? 2.6 : 1.6,
      activePulse.kind === "nuclear" ? 4.5 : 3.2,
    );
  }, [activePulse, size, vp]);

  useEffect(() => {
    let raf = 0;
    let lastTime = performance.now();

    const render = (now: number) => {
      const dt = (now - lastTime) / 1000;
      lastTime = now;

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

      // 1. Living Bayer-dithered water color-field background (Studio/0 DNA!)
      const fieldSources: FieldSource[] = curSpheres.map((s) => {
        const c = worldToScreen({ x: s.cx, y: s.cy }, viewport);
        return {
          x: c.x,
          y: c.y,
          r: Math.max(40, worldRadiusToScreen(s.radius, viewport)),
          rgb: hexToRgb(s.tint),
        };
      });

      const water = waterRef.current;
      water.resize(curSize.width, curSize.height, 16);
      water.step(dt);
      water.draw(ctx, curSize.width, curSize.height, fieldSources, now / 1000);

      // Subtle center datum hairlines
      const origin = worldToScreen({ x: 0, y: 0 }, viewport);
      ctx.strokeStyle = "rgba(18, 38, 58, 0.11)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, Math.round(origin.y) + 0.5);
      ctx.lineTo(curSize.width, Math.round(origin.y) + 0.5);
      ctx.moveTo(Math.round(origin.x) + 0.5, 0);
      ctx.lineTo(Math.round(origin.x) + 0.5, curSize.height);
      ctx.stroke();

      if (curTracks.length === 0) {
        ctx.restore();
        raf = requestAnimationFrame(render);
        return;
      }

      // 2. Machined Frosted-Glass Orbital Dish Vibe-Spheres
      const sphereTintMap = new Map(curSpheres.map((s) => [s.id, s.tint]));
      for (const sphere of curSpheres) {
        const center = worldToScreen({ x: sphere.cx, y: sphere.cy }, viewport);
        const r = Math.max(34, worldRadiusToScreen(sphere.radius, viewport));
        const isHover = curHoverSphere?.id === sphere.id;
        const magDist = Math.hypot(magW.x - sphere.cx, magW.y - sphere.cy);
        const isActiveGravity = magDist < sphere.radius * 1.25;

        // Layer A: Soft floating hardware shadow + luminous frosted glass body
        ctx.save();
        ctx.shadowColor = isHover
          ? "rgba(18, 38, 58, 0.22)"
          : "rgba(30, 90, 140, 0.15)";
        ctx.shadowBlur = isHover ? 28 : 18;
        ctx.shadowOffsetY = isHover ? 10 : 6;
        const dishGrad = ctx.createRadialGradient(
          center.x - r * 0.28,
          center.y - r * 0.30,
          r * 0.08,
          center.x,
          center.y,
          r,
        );
        dishGrad.addColorStop(0, "rgba(255, 255, 255, 0.86)");
        dishGrad.addColorStop(0.65, "rgba(255, 255, 255, 0.56)");
        dishGrad.addColorStop(1, sphere.tint + (isHover ? "44" : "2b"));
        ctx.fillStyle = dishGrad;
        ctx.beginPath();
        ctx.arc(center.x, center.y, r, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        // Layer B: Inner caustic rim + concentric calibration ring
        ctx.save();
        ctx.strokeStyle = sphere.tint + (isHover || isActiveGravity ? "bb" : "66");
        ctx.lineWidth = isHover ? 2 : 1.3;
        ctx.beginPath();
        ctx.arc(center.x, center.y, r, 0, Math.PI * 2);
        ctx.stroke();

        // Crisp specular top-left glass crescent
        ctx.strokeStyle = "rgba(255, 255, 255, 0.95)";
        ctx.lineWidth = 2.2;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.arc(center.x, center.y, r - 2.5, -Math.PI * 0.82, -Math.PI * 0.18);
        ctx.stroke();

        // Inner concentric calibration ring (Studio/0 orbital instrument ring)
        ctx.strokeStyle = "rgba(18, 38, 58, 0.11)";
        ctx.lineWidth = 1;
        ctx.setLineDash([3, 5]);
        ctx.beginPath();
        ctx.arc(center.x, center.y, r * 0.62, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);

        // Center micro-reticle
        ctx.strokeStyle = sphere.tint + "88";
        ctx.lineWidth = 1.1;
        ctx.beginPath();
        ctx.moveTo(center.x - 5, center.y);
        ctx.lineTo(center.x + 5, center.y);
        ctx.moveTo(center.x, center.y - 5);
        ctx.lineTo(center.x, center.y + 5);
        ctx.stroke();

        // Machined 36-tick perimeter bezel (subtle when idle, crisp when hovered/active)
        const tickCount = 36;
        for (let i = 0; i < tickCount; i++) {
          const ang = (i / tickCount) * Math.PI * 2;
          const isCardinal = i % 9 === 0;
          const len = isCardinal ? 6 : 3;
          ctx.strokeStyle = isCardinal
            ? isHover
              ? "#12263a"
              : sphere.tint + "aa"
            : "rgba(18, 38, 58, 0.16)";
          ctx.lineWidth = isCardinal ? 1.4 : 0.9;
          ctx.beginPath();
          ctx.moveTo(center.x + Math.cos(ang) * (r - len), center.y + Math.sin(ang) * (r - len));
          ctx.lineTo(center.x + Math.cos(ang) * r, center.y + Math.sin(ang) * r);
          ctx.stroke();
        }

        // Slow rotating luminous orbital scanner arc along the rim
        const orbitSpeed = isHover || isActiveGravity ? 0.85 : 0.28;
        const startAng = ((now / 1000) * orbitSpeed + sphere.id * 1.4) % (Math.PI * 2);
        ctx.strokeStyle = sphere.tint;
        ctx.lineWidth = isHover || isActiveGravity ? 2.6 : 1.8;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.arc(center.x, center.y, r + 3.5, startAng, startAng + 0.72);
        ctx.stroke();
        ctx.restore();

        // Constellation hairlines from sphere center to its tracks when hovered
        if (isHover) {
          ctx.save();
          ctx.strokeStyle = sphere.tint + "55";
          ctx.lineWidth = 1;
          for (const t of curTracks) {
            if (t.sphere_id !== sphere.id) continue;
            const tp = worldToScreen({ x: t.x, y: t.y }, viewport);
            ctx.beginPath();
            ctx.moveTo(center.x, center.y);
            ctx.lineTo(tp.x, tp.y);
            ctx.stroke();
          }
          ctx.restore();
        }
      }

      // 3. Track Nodes (luminous encased jewel pips)
      for (const t of curTracks) {
        const pt = worldToScreen({ x: t.x, y: t.y }, viewport);
        const inHoverSphere = curHoverSphere?.id === t.sphere_id;
        const isHoverTrack = curHoverTrack?.id === t.id;
        const tint = sphereTintMap.get(t.sphere_id) ?? "#2e7bff";

        ctx.save();
        if (isHoverTrack) {
          ctx.shadowColor = "rgba(255, 159, 46, 0.55)";
          ctx.shadowBlur = 10;
          ctx.fillStyle = "#ff9f2e";
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, 7, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 2.2;
          ctx.stroke();
        } else {
          ctx.fillStyle = inHoverSphere ? "#12263a" : tint;
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, inHoverSphere ? 4.4 : 3.4, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 1.5;
          ctx.stroke();
        }
        ctx.restore();
      }

      // 4. Flight Path Ribbon (white hardware casing + luminous orange core)
      const drawFlightCurve = (pts: Point2D[], isDraft: boolean) => {
        if (pts.length < 2) return;
        const trace = () => {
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
        };

        ctx.save();
        ctx.shadowColor = "rgba(18, 38, 58, 0.14)";
        ctx.shadowBlur = 8;
        ctx.shadowOffsetY = 3;
        ctx.strokeStyle = "rgba(255, 255, 255, 0.96)";
        ctx.lineWidth = isDraft ? 5.5 : 7.5;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        trace();
        ctx.stroke();

        ctx.shadowBlur = 0;
        ctx.shadowOffsetY = 0;
        ctx.strokeStyle = isDraft ? "rgba(255, 159, 46, 0.78)" : "#ff9f2e";
        ctx.lineWidth = isDraft ? 2.6 : 3.2;
        ctx.setLineDash(isDraft ? [6, 5] : []);
        trace();
        ctx.stroke();
        ctx.restore();
      };

      if (curPath.active && curPath.raw_points.length >= 2) {
        drawFlightCurve(curPath.raw_points, false);

        curPath.waypoints.forEach((wp, idx) => {
          const p = worldToScreen(wp, viewport);
          const isCurrent = idx === curPath.step_idx;
          const isPast = idx < curPath.step_idx;

          ctx.save();
          ctx.shadowColor = isCurrent ? "rgba(255, 159, 46, 0.5)" : "rgba(18, 38, 58, 0.18)";
          ctx.shadowBlur = isCurrent ? 14 : 5;
          ctx.fillStyle = isCurrent ? "#ff9f2e" : isPast ? "#cfdfe8" : "#ffffff";
          ctx.strokeStyle = isCurrent ? "#ffffff" : isPast ? "#5d7487" : "#12263a";
          ctx.lineWidth = isCurrent ? 2.6 : 1.7;
          ctx.beginPath();
          ctx.arc(p.x, p.y, isCurrent ? 8 : 5.2, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          ctx.restore();
        });
      }

      if (draftPathRef.current.length >= 2) {
        drawFlightCurve(draftPathRef.current, true);
      }

      // 5. Candidate Radar rays & spectrum pips
      const magS = worldToScreen(magW, viewport);
      for (const c of curCands) {
        const cp = worldToScreen({ x: c.x, y: c.y }, viewport);
        ctx.save();
        ctx.strokeStyle = c.chosen ? "rgba(46, 123, 255, 0.85)" : "rgba(18, 38, 58, 0.2)";
        ctx.lineWidth = c.chosen ? 2 : 1;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(magS.x, magS.y);
        ctx.lineTo(cp.x, cp.y);
        ctx.stroke();
        ctx.restore();

        ctx.save();
        if (c.chosen) {
          const pulse = 1 + 0.18 * Math.sin(now / 260);
          ctx.strokeStyle = c.wildcard ? "#ff9f2e" : "#2e7bff";
          ctx.lineWidth = 2.2;
          ctx.beginPath();
          ctx.arc(cp.x, cp.y, 11 * pulse, 0, Math.PI * 2);
          ctx.stroke();

          ctx.fillStyle = c.wildcard ? "#ff9f2e" : "#2e7bff";
          ctx.beginPath();
          ctx.arc(cp.x, cp.y, 5.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 2;
          ctx.stroke();
        } else {
          ctx.fillStyle = "#ffffff";
          ctx.strokeStyle = "#12263a";
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.arc(cp.x, cp.y, 4.4, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        }
        ctx.restore();
      }

      // 6. Elastic Leash & Rocchio Pull Tethers
      if (curPath.active && curPath.waypoints[curPath.step_idx]) {
        const wpS = worldToScreen(curPath.waypoints[curPath.step_idx], viewport);
        ctx.save();
        ctx.strokeStyle = "#ff9f2e";
        ctx.lineWidth = 2.2;
        ctx.beginPath();
        ctx.moveTo(magS.x, magS.y);
        ctx.lineTo(wpS.x, wpS.y);
        ctx.stroke();
        ctx.restore();
      }

      if (curRocchio) {
        const rocS = worldToScreen(curRocchio, viewport);
        ctx.save();
        ctx.strokeStyle = "#18c9a8";
        ctx.lineWidth = 1.8;
        ctx.setLineDash([3, 4]);
        ctx.beginPath();
        ctx.moveTo(magS.x, magS.y);
        ctx.lineTo(rocS.x, rocS.y);
        ctx.stroke();
        ctx.restore();
      }

      // 7. Shockwave Ring
      if (curPulse) {
        const age = (performance.now() - curPulse.startedAt) / 1000;
        if (age < 1.5) {
          const t = age / 1.5;
          const pS = worldToScreen({ x: curPulse.x, y: curPulse.y }, viewport);
          const color = curPulse.kind === "nuclear" ? "#f43f5e" : "#18c9a8";
          ctx.save();
          ctx.strokeStyle = color;
          ctx.globalAlpha = Math.max(0, 1 - t);
          ctx.lineWidth = curPulse.kind === "nuclear" ? 3.2 : 2.4;
          ctx.beginPath();
          ctx.arc(pS.x, pS.y, 14 + t * 120, 0, Math.PI * 2);
          ctx.stroke();
          if (curPulse.kind === "nuclear") {
            ctx.setLineDash([5, 5]);
            ctx.beginPath();
            ctx.arc(pS.x, pS.y, 6 + t * 72, 0, Math.PI * 2);
            ctx.stroke();
          }
          ctx.restore();
        }
      }

      // 8. Live Taste Magnet — Recessed Deep-Ink Compass Puck
      ctx.save();
      const breathe = 20 + Math.sin(now / 420) * 2.5;
      ctx.strokeStyle = "rgba(46, 123, 255, 0.34)";
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, breathe, 0, Math.PI * 2);
      ctx.stroke();

      ctx.shadowColor = "rgba(18, 38, 58, 0.30)";
      ctx.shadowBlur = 14;
      ctx.shadowOffsetY = 4;
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 14, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      ctx.save();
      ctx.fillStyle = "#12263a";
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 10.2, 0, Math.PI * 2);
      ctx.fill();

      const sweep = (now / 850) % (Math.PI * 2);
      ctx.strokeStyle = "#1fd1e8";
      ctx.lineWidth = 2;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 6.4, sweep, sweep + 1.2);
      ctx.stroke();

      ctx.fillStyle = "#ff9f2e";
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 3.2, 0, Math.PI * 2);
      ctx.fill();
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

    // Drop a tactile ripple into the water field on every press
    waterRef.current.splash(sx, sy, 1.0, 2.2);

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

    // Leave a silky water wake as the pointer glides across the field
    if (cursorScreen) {
      waterRef.current.wake(
        cursorScreen.x,
        cursorScreen.y,
        sx,
        sy,
        dragModeRef.current === "draw" ? 0.65 : 0.22,
      );
    }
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
    setVp({ panX: -70, panY: 0, zoom: 1 });
  };

  const chosenCand = candidates.find((c) => c.chosen);
  const chosenScreen = chosenCand
    ? worldToScreen({ x: chosenCand.x, y: chosenCand.y }, getViewport())
    : null;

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

      {/* Crisp DOM Sphere Index Pills */}
      {spheres.map((sphere) => {
        const topEdge = worldToScreen(
          { x: sphere.cx, y: sphere.cy + sphere.radius },
          getViewport(),
        );
        const isHover = hoveredSphere?.id === sphere.id;
        return (
          <div
            key={sphere.id}
            className="hw-chip"
            style={{
              position: "absolute",
              left: topEdge.x,
              top: topEdge.y - 18,
              transform: "translate(-50%, -50%)",
              pointerEvents: "none",
              ["--chip-c" as string]: sphere.tint,
              background: isHover ? "var(--ink)" : undefined,
              color: isHover ? "var(--paper)" : undefined,
              transition: "background 120ms ease, color 120ms ease",
            }}
          >
            <span
              style={{
                width: 6,
                height: 6,
                borderRadius: "50%",
                background: sphere.tint,
              }}
            />
            S{String(sphere.id + 1).padStart(2, "0")} · {sphere.track_count}
          </div>
        );
      })}

      {/* Crisp DOM Pill for Next Chosen Track */}
      {chosenCand && chosenScreen && (
        <div
          className="hw-glass"
          style={{
            position: "absolute",
            left: chosenScreen.x + 16,
            top: chosenScreen.y - 26,
            padding: "5px 10px",
            borderRadius: 9,
            pointerEvents: "none",
            display: "flex",
            alignItems: "center",
            gap: 6,
            fontSize: 10,
            fontWeight: 700,
          }}
        >
          <span
            style={{
              width: 7,
              height: 7,
              borderRadius: "50%",
              background: chosenCand.wildcard ? "var(--spec-8)" : "var(--spec-1)",
            }}
          />
          <span style={{ color: chosenCand.wildcard ? "var(--spec-8)" : "var(--spec-1)" }}>
            {chosenCand.wildcard ? "WILD" : "NEXT"}
          </span>
          <span>{chosenCand.title}</span>
        </div>
      )}

      {/* Empty State DOM Card */}
      {tracks.length === 0 && (
        <div
          className="hw-card"
          style={{
            position: "absolute",
            left: "50%",
            top: "50%",
            transform: "translate(-50%, -50%)",
            padding: "18px 24px",
            textAlign: "center",
            pointerEvents: "none",
          }}
        >
          <div className="doto-hero" style={{ fontSize: 22 }}>
            NO VECTORS YET
          </div>
          <div style={{ color: "var(--ink-soft)", marginTop: 6, fontSize: 11 }}>
            OPEN ENGINE TO START SPOTIFY DAEMON
          </div>
        </div>
      )}

      {/* Frosted-Glass Hover Inspection Card */}
      {cursorScreen && (hoveredTrack || hoveredSphere) && dragModeRef.current === "none" && (
        <div
          className="hw-glass"
          style={{
            position: "absolute",
            left: Math.min(size.width - 270, cursorScreen.x + 18),
            top: Math.min(size.height - 170, cursorScreen.y + 18),
            width: 248,
            padding: "10px 12px",
            pointerEvents: "none",
            zIndex: 20,
          }}
        >
          {hoveredTrack ? (
            <div>
              <span className="hw-chip" style={{ ["--chip-c" as string]: "var(--spec-8)" }}>
                TRACK NODE
              </span>
              <div style={{ fontWeight: 700, fontSize: 13, marginTop: 6 }}>
                {hoveredTrack.title}
              </div>
              <div style={{ color: "var(--ink-soft)", fontSize: 11 }}>{hoveredTrack.artist}</div>
            </div>
          ) : hoveredSphere ? (
            <div>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: 8,
                }}
              >
                <span className="hw-chip" style={{ ["--chip-c" as string]: hoveredSphere.tint }}>
                  SPHERE S{String(hoveredSphere.id + 1).padStart(2, "0")}
                </span>
                <span className="doto-hero" style={{ fontSize: 16 }}>
                  {hoveredSphere.track_count}
                </span>
              </div>
              {hoveredSphere.top_tracks.slice(0, 4).map((t) => (
                <div
                  key={t.id}
                  style={{
                    fontSize: 11,
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    padding: "2px 0",
                    display: "flex",
                    alignItems: "center",
                    gap: 6,
                  }}
                >
                  <span
                    style={{
                      width: 5,
                      height: 5,
                      borderRadius: "50%",
                      background: hoveredSphere.tint,
                      flex: "none",
                    }}
                  />
                  <span style={{ fontWeight: 700 }}>{t.title}</span>
                  <span style={{ color: "var(--ink-soft)" }}>— {t.artist}</span>
                </div>
              ))}
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
};
