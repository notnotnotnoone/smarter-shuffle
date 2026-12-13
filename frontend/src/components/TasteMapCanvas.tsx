import React, { useEffect, useRef, useState } from "react";
import {
  findNearestSphere,
  resamplePolyline,
  screenToWorld,
  worldRadiusToScreen,
  worldToScreen,
  type Viewport,
} from "../lib/geometry";
import { AmbientWaterBackdrop, type FieldSource } from "../lib/waterField";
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
  const backdropRef = useRef<AmbientWaterBackdrop>(new AmbientWaterBackdrop());
  const lastPulseIdRef = useRef<string | null>(null);

  const [size, setSize] = useState({ width: 1200, height: 800 });
  // Default zoom=0.72 gives wide, airy breathing room between all 6 clusters
  const [vp, setVp] = useState<{ panX: number; panY: number; zoom: number }>({
    panX: -95,
    panY: 8,
    zoom: 0.74,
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

  // Ripple on +2.5 Like / -2.5 Nuclear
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
    backdropRef.current.splash(
      p.x,
      p.y,
      activePulse.kind === "nuclear" ? "#f43f5e" : "#18c9a8",
      activePulse.kind === "nuclear" ? 190 : 140,
      1.15,
    );
  }, [activePulse, size, vp]);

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

      animMagnetRef.current.x += (curMagnet.x - animMagnetRef.current.x) * 0.14;
      animMagnetRef.current.y += (curMagnet.y - animMagnetRef.current.y) * 0.14;
      const magW = animMagnetRef.current;

      const origin = worldToScreen({ x: 0, y: 0 }, viewport);

      // 1. Calm luminous Studio/0 backdrop + soft atmospheric clouds + hairline grid
      const fieldSources: FieldSource[] = curSpheres.map((s) => {
        const c = worldToScreen({ x: s.cx, y: s.cy }, viewport);
        return {
          x: c.x,
          y: c.y,
          r: Math.max(32, worldRadiusToScreen(s.radius, viewport)),
          tint: s.tint,
        };
      });

      backdropRef.current.draw(
        ctx,
        curSize.width,
        curSize.height,
        origin.x,
        origin.y,
        curVp.zoom,
        fieldSources,
        now,
      );

      if (curTracks.length === 0) {
        ctx.restore();
        raf = requestAnimationFrame(render);
        return;
      }

      // 2. Refined Organic Territory Orbs (ultra-clean luminous lenses, zero heavy clip-art bezels)
      const sphereTintMap = new Map(curSpheres.map((s) => [s.id, s.tint]));
      for (const sphere of curSpheres) {
        const center = worldToScreen({ x: sphere.cx, y: sphere.cy }, viewport);
        const r = Math.max(26, worldRadiusToScreen(sphere.radius, viewport));
        const isHover = curHoverSphere?.id === sphere.id;

        // Soft glowing core cloud inside the territory
        ctx.save();
        const cloudGrad = ctx.createRadialGradient(
          center.x - r * 0.15,
          center.y - r * 0.15,
          r * 0.05,
          center.x,
          center.y,
          r * 1.12,
        );
        cloudGrad.addColorStop(0, sphere.tint + (isHover ? "30" : "1e"));
        cloudGrad.addColorStop(0.65, sphere.tint + (isHover ? "18" : "0e"));
        cloudGrad.addColorStop(1, sphere.tint + "00");
        ctx.fillStyle = cloudGrad;
        ctx.beginPath();
        ctx.arc(center.x, center.y, r * 1.12, 0, Math.PI * 2);
        ctx.fill();

        // Whisper-thin precision orbital boundary (crisp on hover, subtle when idle)
        ctx.strokeStyle = sphere.tint + (isHover ? "cc" : "44");
        ctx.lineWidth = isHover ? 1.5 : 1;
        ctx.beginPath();
        ctx.arc(center.x, center.y, r, 0, Math.PI * 2);
        ctx.stroke();

        // Subtle inner dashed ring only on hover
        if (isHover) {
          ctx.strokeStyle = sphere.tint + "55";
          ctx.lineWidth = 1;
          ctx.setLineDash([3, 5]);
          ctx.beginPath();
          ctx.arc(center.x, center.y, r * 0.58, 0, Math.PI * 2);
          ctx.stroke();
          ctx.setLineDash([]);
        }
        ctx.restore();
      }

      // 3. Dense Constellation Track Stars (220+ real-feeling points!)
      for (let i = 0; i < curTracks.length; i++) {
        const t = curTracks[i];
        const pt = worldToScreen({ x: t.x, y: t.y }, viewport);
        const inHoverSphere = curHoverSphere?.id === t.sphere_id;
        const isHoverTrack = curHoverTrack?.id === t.id;
        const tint = sphereTintMap.get(t.sphere_id) ?? "#2e7bff";
        const isBridge = t.id.startsWith("bridge_");

        ctx.save();
        if (isHoverTrack) {
          ctx.shadowColor = "rgba(255, 159, 46, 0.55)";
          ctx.shadowBlur = 10;
          ctx.fillStyle = "#ff9f2e";
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, 6, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 2;
          ctx.stroke();
        } else {
          const baseR = isBridge ? 2.1 : i % 5 === 0 ? 3.0 : 2.1;
          ctx.fillStyle = isBridge
            ? "#5d7487"
            : inHoverSphere
              ? "#12263a"
              : tint;
          ctx.globalAlpha = isBridge ? 0.55 : inHoverSphere ? 0.88 : 0.68;
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, inHoverSphere ? baseR + 0.6 : baseR, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
      }

      // 4. Flight Path Ribbon (crisp white casing + luminous orange core)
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
        ctx.shadowColor = "rgba(18, 38, 58, 0.12)";
        ctx.shadowBlur = 8;
        ctx.shadowOffsetY = 2;
        ctx.strokeStyle = "rgba(255, 255, 255, 0.94)";
        ctx.lineWidth = isDraft ? 5 : 6.5;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        trace();
        ctx.stroke();

        ctx.shadowBlur = 0;
        ctx.shadowOffsetY = 0;
        ctx.strokeStyle = isDraft ? "rgba(255, 159, 46, 0.78)" : "#ff9f2e";
        ctx.lineWidth = isDraft ? 2.4 : 2.8;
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
          ctx.shadowColor = isCurrent ? "rgba(255, 159, 46, 0.45)" : "rgba(18, 38, 58, 0.14)";
          ctx.shadowBlur = isCurrent ? 12 : 4;
          ctx.fillStyle = isCurrent ? "#ff9f2e" : isPast ? "#cfdfe8" : "#ffffff";
          ctx.strokeStyle = isCurrent ? "#ffffff" : isPast ? "#5d7487" : "#12263a";
          ctx.lineWidth = isCurrent ? 2.4 : 1.5;
          ctx.beginPath();
          ctx.arc(p.x, p.y, isCurrent ? 7 : 4.6, 0, Math.PI * 2);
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
        ctx.strokeStyle = c.chosen ? "rgba(46, 123, 255, 0.8)" : "rgba(18, 38, 58, 0.16)";
        ctx.lineWidth = c.chosen ? 1.8 : 1;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(magS.x, magS.y);
        ctx.lineTo(cp.x, cp.y);
        ctx.stroke();
        ctx.restore();

        ctx.save();
        if (c.chosen) {
          const pulse = 1 + 0.16 * Math.sin(now / 260);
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
          ctx.lineWidth = 1.4;
          ctx.beginPath();
          ctx.arc(cp.x, cp.y, 3.8, 0, Math.PI * 2);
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
          ctx.lineWidth = curPulse.kind === "nuclear" ? 3 : 2.2;
          ctx.beginPath();
          ctx.arc(pS.x, pS.y, 14 + t * 115, 0, Math.PI * 2);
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

      // 8. Live Taste Magnet — Recessed Deep-Ink Compass Puck
      ctx.save();
      const breathe = 18 + Math.sin(now / 420) * 2.2;
      ctx.strokeStyle = "rgba(46, 123, 255, 0.30)";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, breathe, 0, Math.PI * 2);
      ctx.stroke();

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

      const sweep = (now / 850) % (Math.PI * 2);
      ctx.strokeStyle = "#1fd1e8";
      ctx.lineWidth = 1.8;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.arc(magS.x, magS.y, 6, sweep, sweep + 1.2);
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

    backdropRef.current.splash(sx, sy, drawMode ? "#ff9f2e" : "#2e7bff", 95, 0.85);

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
      if (!prev || Math.hypot(w.x - prev.x, w.y - prev.y) > 0.03) {
        pts.push(w);
      }
      return;
    }

    const sphere = findNearestSphere(w, spheres);
    setHoveredSphere(sphere);

    let closest: TrackNode | null = null;
    let bestD = 0.055 / vp.zoom;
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
      zoom: Math.max(0.45, Math.min(3.5, prev.zoom * factor)),
    }));
  };

  const handleDoubleClick = () => {
    setVp({ panX: -95, panY: 8, zoom: 0.74 });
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
              top: topEdge.y - 14,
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
            top: chosenScreen.y - 24,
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
            left: Math.min(size.width - 610, Math.max(16, cursorScreen.x + 20)),
            top: Math.min(size.height - 170, Math.max(76, cursorScreen.y + 18)),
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
