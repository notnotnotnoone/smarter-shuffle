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

  useEffect(() => {
    let raf = 0;

    const render = (now: number) => {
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

      // 1. Studio/0 cool luminous paper ground
      ctx.fillStyle = "#f7fbfd";
      ctx.fillRect(0, 0, curSize.width, curSize.height);

      // 2. Soft luminous color-field ambient emissions under each sphere
      for (const sphere of curSpheres) {
        const center = worldToScreen({ x: sphere.cx, y: sphere.cy }, viewport);
        const r = Math.max(36, worldRadiusToScreen(sphere.radius, viewport));
        const isHover = curHoverSphere?.id === sphere.id;

        const fieldGrad = ctx.createRadialGradient(
          center.x,
          center.y,
          r * 0.1,
          center.x,
          center.y,
          r * 1.95,
        );
        fieldGrad.addColorStop(0, sphere.tint + (isHover ? "42" : "2b"));
        fieldGrad.addColorStop(0.55, sphere.tint + (isHover ? "18" : "0e"));
        fieldGrad.addColorStop(1, sphere.tint + "00");
        ctx.fillStyle = fieldGrad;
        ctx.beginPath();
        ctx.arc(center.x, center.y, r * 1.95, 0, Math.PI * 2);
        ctx.fill();
      }

      // 3. Studio/0 crisp architectural graph paper (minor + major grid)
      const origin = worldToScreen({ x: 0, y: 0 }, viewport);
      const cellPx = Math.max(18, Math.min(36, 22 * curVp.zoom));
      const majorPx = cellPx * 5;

      const drawGrid = (step: number, stroke: string) => {
        const sx = ((origin.x % step) + step) % step;
        const sy = ((origin.y % step) + step) % step;
        ctx.strokeStyle = stroke;
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let x = sx; x < curSize.width; x += step) {
          const rx = Math.round(x) + 0.5;
          ctx.moveTo(rx, 0);
          ctx.lineTo(rx, curSize.height);
        }
        for (let y = sy; y < curSize.height; y += step) {
          const ry = Math.round(y) + 0.5;
          ctx.moveTo(0, ry);
          ctx.lineTo(curSize.width, ry);
        }
        ctx.stroke();
      };

      drawGrid(cellPx, "rgba(207, 223, 232, 0.45)");
      drawGrid(majorPx, "rgba(181, 206, 221, 0.72)");

      // Center datum hairlines
      ctx.strokeStyle = "rgba(18, 38, 58, 0.14)";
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

      // 4. Frosted Glass Containment Vibe-Spheres
      for (const sphere of curSpheres) {
        const center = worldToScreen({ x: sphere.cx, y: sphere.cy }, viewport);
        const r = Math.max(28, worldRadiusToScreen(sphere.radius, viewport));
        const isHover = curHoverSphere?.id === sphere.id;

        // Soft blue-tinted drop shadow beneath glass containment ring
        ctx.save();
        ctx.shadowColor = "rgba(30, 90, 140, 0.14)";
        ctx.shadowBlur = isHover ? 24 : 14;
        ctx.shadowOffsetY = 6;
        ctx.fillStyle = "rgba(255, 255, 255, 0.52)";
        ctx.beginPath();
        ctx.arc(center.x, center.y, r, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        // Tinted frosted glass inner wash
        ctx.save();
        ctx.fillStyle = sphere.tint + (isHover ? "28" : "16");
        ctx.beginPath();
        ctx.arc(center.x, center.y, r, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();

        // Outer machined rim + crisp specular inner edge
        ctx.save();
        ctx.strokeStyle = isHover ? sphere.tint : sphere.tint + "78";
        ctx.lineWidth = isHover ? 2 : 1.25;
        ctx.beginPath();
        ctx.arc(center.x, center.y, r, 0, Math.PI * 2);
        ctx.stroke();

        ctx.strokeStyle = "rgba(255, 255, 255, 0.85)";
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.arc(center.x, center.y, r - 1.5, -Math.PI * 0.85, -Math.PI * 0.15);
        ctx.stroke();

        // Subtle 4 cardinal notch ticks on hovered sphere
        if (isHover) {
          ctx.strokeStyle = "#12263a";
          ctx.lineWidth = 1.4;
          for (let a = 0; a < 4; a++) {
            const ang = (a * Math.PI) / 2;
            ctx.beginPath();
            ctx.moveTo(center.x + Math.cos(ang) * (r - 5), center.y + Math.sin(ang) * (r - 5));
            ctx.lineTo(center.x + Math.cos(ang) * (r + 5), center.y + Math.sin(ang) * (r + 5));
            ctx.stroke();
          }
        }
        ctx.restore();
      }

      // 5. Track Nodes (crisp glowing jewel pips)
      const sphereTintMap = new Map(curSpheres.map((s) => [s.id, s.tint]));
      for (const t of curTracks) {
        const pt = worldToScreen({ x: t.x, y: t.y }, viewport);
        const inHoverSphere = curHoverSphere?.id === t.sphere_id;
        const isHoverTrack = curHoverTrack?.id === t.id;
        const tint = sphereTintMap.get(t.sphere_id) ?? "#2e7bff";

        ctx.save();
        if (isHoverTrack) {
          ctx.fillStyle = "#ff9f2e";
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, 6.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 2;
          ctx.stroke();
        } else {
          ctx.fillStyle = inHoverSphere ? "#12263a" : tint;
          ctx.globalAlpha = inHoverSphere ? 0.92 : 0.72;
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, inHoverSphere ? 3.8 : 3, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 1.2;
          ctx.stroke();
        }
        ctx.restore();
      }

      // 6. Flight Path Ribbon (white casing + luminous orange core)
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

        // White plastic halo casing
        ctx.save();
        ctx.strokeStyle = "rgba(255, 255, 255, 0.92)";
        ctx.lineWidth = isDraft ? 5 : 6.5;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        trace();
        ctx.stroke();

        // Luminous orange core
        ctx.strokeStyle = isDraft ? "rgba(255, 159, 46, 0.75)" : "#ff9f2e";
        ctx.lineWidth = isDraft ? 2.5 : 3;
        ctx.setLineDash(isDraft ? [6, 5] : []);
        trace();
        ctx.stroke();
        ctx.restore();
      };

      if (curPath.active && curPath.raw_points.length >= 2) {
        drawFlightCurve(curPath.raw_points, false);

        // Machined waypoint nodes
        curPath.waypoints.forEach((wp, idx) => {
          const p = worldToScreen(wp, viewport);
          const isCurrent = idx === curPath.step_idx;
          const isPast = idx < curPath.step_idx;

          ctx.save();
          ctx.shadowColor = isCurrent ? "rgba(255, 159, 46, 0.45)" : "rgba(18, 38, 58, 0.16)";
          ctx.shadowBlur = isCurrent ? 12 : 4;
          ctx.fillStyle = isCurrent ? "#ff9f2e" : isPast ? "#cfdfe8" : "#ffffff";
          ctx.strokeStyle = isCurrent ? "#ffffff" : isPast ? "#5d7487" : "#12263a";
          ctx.lineWidth = isCurrent ? 2.5 : 1.6;
          ctx.beginPath();
          ctx.arc(p.x, p.y, isCurrent ? 7.5 : 5, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          ctx.restore();
        });
      }

      if (draftPathRef.current.length >= 2) {
        drawFlightCurve(draftPathRef.current, true);
      }

      // 7. Candidate Radar rays & spectrum pips (zero overlapping canvas text)
      const magS = worldToScreen(magW, viewport);
      for (const c of curCands) {
        const cp = worldToScreen({ x: c.x, y: c.y }, viewport);
        ctx.save();
        ctx.strokeStyle = c.chosen ? "rgba(46, 123, 255, 0.78)" : "rgba(18, 38, 58, 0.18)";
        ctx.lineWidth = c.chosen ? 1.8 : 1;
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
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(cp.x, cp.y, 10 * pulse, 0, Math.PI * 2);
          ctx.stroke();

          ctx.fillStyle = c.wildcard ? "#ff9f2e" : "#2e7bff";
          ctx.beginPath();
          ctx.arc(cp.x, cp.y, 5, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 2;
          ctx.stroke();
        } else {
          ctx.fillStyle = "#ffffff";
          ctx.strokeStyle = "#12263a";
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.arc(cp.x, cp.y, 4.2, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        }
        ctx.restore();
      }

      // 8. Elastic Leash & Rocchio Pull Tethers
      if (curPath.active && curPath.waypoints[curPath.step_idx]) {
        const wpS = worldToScreen(curPath.waypoints[curPath.step_idx], viewport);
        ctx.save();
        ctx.strokeStyle = "#ff9f2e";
        ctx.lineWidth = 2;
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
        ctx.lineWidth = 1.6;
        ctx.setLineDash([3, 4]);
        ctx.beginPath();
        ctx.moveTo(magS.x, magS.y);
        ctx.lineTo(rocS.x, rocS.y);
        ctx.stroke();
        ctx.restore();
      }

      // 9. Animated Pulse / Shockwave (+2.5 Like teal / -2.5 Nuclear vermilion)
      if (curPulse) {
        const age = (performance.now() - curPulse.startedAt) / 1000;
        if (age < 1.5) {
          const t = age / 1.5;
          const pS = worldToScreen({ x: curPulse.x, y: curPulse.y }, viewport);
          const color = curPulse.kind === "nuclear" ? "#f43f5e" : "#18c9a8";
          ctx.save();
          ctx.strokeStyle = color;
          ctx.globalAlpha = Math.max(0, 1 - t);
          ctx.lineWidth = curPulse.kind === "nuclear" ? 3 : 2.2;
          ctx.beginPath();
          ctx.arc(pS.x, pS.y, 14 + t * 110, 0, Math.PI * 2);
          ctx.stroke();
          if (curPulse.kind === "nuclear") {
            ctx.setLineDash([5, 5]);
            ctx.beginPath();
            ctx.arc(pS.x, pS.y, 6 + t * 65, 0, Math.PI * 2);
            ctx.stroke();
          }
          ctx.restore();
        }
      }

      // 10. Live Taste Magnet — Recessed Deep-Ink Compass Puck with Sweeping Echo Ring
      ctx.save();
      const breathe = 18 + Math.sin(now / 420) * 2.5;
      ctx.strokeStyle = "rgba(46, 123, 255, 0.28)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, breathe, 0, Math.PI * 2);
      ctx.stroke();

      // White plastic collar + deep navy core + bright signal jewel
      ctx.shadowColor = "rgba(18, 38, 58, 0.28)";
      ctx.shadowBlur = 12;
      ctx.shadowOffsetY = 3;
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 13, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      ctx.save();
      ctx.fillStyle = "#12263a";
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 9.5, 0, Math.PI * 2);
      ctx.fill();

      // Rotating tiny radar sweep wedge inside the magnet puck
      const sweep = (now / 900) % (Math.PI * 2);
      ctx.strokeStyle = "#1fd1e8";
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 6, sweep, sweep + 1.1);
      ctx.stroke();

      ctx.fillStyle = "#ff9f2e";
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 3, 0, Math.PI * 2);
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

      {/* Crisp DOM Sphere Index Pills (never rasterized on canvas!) */}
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
              top: topEdge.y - 16,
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
            left: chosenScreen.x + 14,
            top: chosenScreen.y - 26,
            padding: "4px 9px",
            borderRadius: 8,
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
