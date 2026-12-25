import { useEffect, useRef } from 'react';
import type { CellAfterState, GridCell, InterventionKind, LayerId } from '../types';

interface Canyon3DViewProps {
  cells: GridCell[];
  afterStates: Record<string, CellAfterState> | null;
  placements: Record<string, InterventionKind>;
  layer: LayerId;
  hour: number;
  theme: 'dark' | 'light';
  selectedCellId: string | null;
  onSelectCell: (cellId: string) => void;
}

function lerpHex(a: string, b: string, t: number): [number, number, number] {
  const c = Math.max(0, Math.min(1, t));
  const ah = parseInt(a.slice(1), 16);
  const bh = parseInt(b.slice(1), 16);
  const ar = (ah >> 16) & 255, ag = (ah >> 8) & 255, ab = ah & 255;
  const br = (bh >> 16) & 255, bg = (bh >> 8) & 255, bb = bh & 255;
  return [Math.round(ar + (br - ar) * c), Math.round(ag + (bg - ag) * c), Math.round(ab + (bb - ab) * c)];
}

function rgbStr(rgb: [number, number, number], shade = 1, alpha = 1): string {
  const r = Math.max(0, Math.min(255, Math.round(rgb[0] * shade)));
  const g = Math.max(0, Math.min(255, Math.round(rgb[1] * shade)));
  const b = Math.max(0, Math.min(255, Math.round(rgb[2] * shade)));
  return alpha < 1 ? `rgba(${r},${g},${b},${alpha})` : `rgb(${r},${g},${b})`;
}

function thermalRgb(norm: number): [number, number, number] {
  const t = Math.max(0, Math.min(1, norm));
  if (t < 0.26) return lerpHex('#06b6d4', '#34d399', t / 0.26);
  if (t < 0.52) return lerpHex('#34d399', '#facc15', (t - 0.26) / 0.26);
  if (t < 0.78) return lerpHex('#facc15', '#f97316', (t - 0.52) / 0.26);
  return lerpHex('#f97316', '#f43f5e', (t - 0.78) / 0.22);
}

export default function Canyon3DView({
  cells,
  afterStates,
  placements,
  layer,
  hour,
  theme,
  selectedCellId,
  onSelectCell,
}: Canyon3DViewProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const yawRef = useRef<number>(-0.72);
  const pitchRef = useRef<number>(0.56);
  const dragRef = useRef<{ active: boolean; x: number; y: number; moved: boolean }>({
    active: false,
    x: 0,
    y: 0,
    moved: false,
  });
  const hitPolysRef = useRef<Array<{ id: string; cx: number; cy: number; r: number }>>([]);

  const draw = () => {
    const canvas = canvasRef.current;
    if (!canvas || cells.length === 0) return;
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(rect.width * dpr) || canvas.height !== Math.round(rect.height * dpr)) {
      canvas.width = Math.round(rect.width * dpr);
      canvas.height = Math.round(rect.height * dpr);
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const w = rect.width;
    const h = rect.height;
    const isDark = theme === 'dark';

    // Sky/ground mood shifts smoothly with time-lapse hour (sunrise -> noon -> dusk -> night)
    const sunElev = Math.sin(((hour - 6) / 12) * Math.PI);
    const isDay = hour >= 6 && hour <= 18;
    const bgGrad = ctx.createLinearGradient(0, 0, 0, h);
    if (isDark) {
      bgGrad.addColorStop(0, isDay ? '#0d1926' : '#060a10');
      bgGrad.addColorStop(1, '#091119');
    } else {
      bgGrad.addColorStop(0, isDay ? '#dce8f2' : '#cad5e2');
      bgGrad.addColorStop(1, '#eef2f5');
    }
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, w, h);

    // Sun shadow vector (east -> overhead -> west)
    const shadowLen = isDay ? Math.max(0.18, (1.15 - Math.max(0.1, sunElev)) * 0.95) : 0.35;
    const sunAngle = ((hour - 12) / 6) * (Math.PI / 2.2);
    const shDx = isDay ? -Math.sin(sunAngle) * shadowLen : -0.25;
    const shDy = isDay ? -Math.cos(sunAngle) * 0.38 * shadowLen : -0.2;

    const yaw = yawRef.current;
    const pitch = pitchRef.current;
    const cosY = Math.cos(yaw);
    const sinY = Math.sin(yaw);
    const centerX = w * 0.5 + 150; // Offset nicely clear of left floating rail on desktop
    const centerY = h * 0.54;
    const scale = Math.min(w * 0.62, h * 0.88) / 22;

    const project = (gx: number, gy: number, gz: number): [number, number, number] => {
      const rx = gx * cosY - gy * sinY;
      const ry = gx * sinY + gy * cosY;
      const px = centerX + rx * scale;
      const py = centerY + ry * scale * Math.sin(pitch) - gz * scale * Math.cos(pitch) * 1.15;
      return [px, py, ry];
    };

    const deltas = cells.map((c) => c.delta_t_c);
    const minD = Math.min(...deltas);
    const maxD = Math.max(...deltas);
    const spanD = Math.max(0.5, maxD - minD);
    const minElev = Math.min(...cells.map((c) => c.elevation_m));

    // Painter's algorithm sort (back to front)
    const sorted = [...cells].map((c) => {
      const gx = c.col - 9.5;
      const gy = 9.5 - c.row;
      const depth = gx * sinY + gy * cosY;
      return { cell: c, gx, gy, depth };
    });
    sorted.sort((a, b) => a.depth - b.depth);

    const hits: Array<{ id: string; cx: number; cy: number; r: number }> = [];
    const half = 0.44;

    // Draw ground shadows pass first
    ctx.fillStyle = isDark ? 'rgba(0, 0, 0, 0.38)' : 'rgba(15, 23, 42, 0.16)';
    for (const item of sorted) {
      const c = item.cell;
      const bh = 0.25 + c.building_density * 3.1;
      if (bh < 0.5) continue;
      const s1 = project(item.gx + shDx * bh, item.gy + shDy * bh, 0);
      const s2 = project(item.gx + half + shDx * bh, item.gy - half + shDy * bh, 0);
      const s3 = project(item.gx + half + shDx * bh, item.gy + half + shDy * bh, 0);
      const s4 = project(item.gx - half + shDx * bh, item.gy + half + shDy * bh, 0);
      ctx.beginPath();
      ctx.moveTo(s1[0], s1[1]);
      ctx.lineTo(s2[0], s2[1]);
      ctx.lineTo(s3[0], s3[1]);
      ctx.lineTo(s4[0], s4[1]);
      ctx.closePath();
      ctx.fill();
    }

    // Draw extruded prisms
    for (const item of sorted) {
      const c = item.cell;
      const after = afterStates ? afterStates[c.id] : undefined;
      const effD = after ? after.delta_t_c : c.delta_t_c;
      const applied = placements[c.id];
      const elevBoost = Math.max(0, (c.elevation_m - minElev) * 0.08);
      const height = 0.22 + c.building_density * 3.1 + elevBoost;

      let baseColor: [number, number, number];
      if (layer === 'flood') {
        const f = Math.max(0, Math.min(1, c.flood_risk_score / 100));
        baseColor = f < 0.5 ? lerpHex('#10b981', '#38bdf8', f * 2) : lerpHex('#38bdf8', '#1d4ed8', (f - 0.5) * 2);
      } else if (layer === 'combined') {
        const cb = Math.max(0, Math.min(1, c.combined_hazard_score / 100));
        baseColor = thermalRgb(cb);
      } else if (layer === 'ndvi' || layer === 'green') {
        baseColor = lerpHex('#334155', '#10b981', Math.max(0, Math.min(1, c.green_cover * 1.4)));
      } else if (applied === 'tree') {
        baseColor = [16, 185, 129];
      } else if (applied === 'cool_roof') {
        baseColor = [56, 189, 248];
      } else if (applied === 'pocket_park') {
        baseColor = [45, 212, 191];
      } else {
        baseColor = thermalRgb((effD - minD) / spanD);
      }

      const x0 = item.gx - half, x1 = item.gx + half;
      const y0 = item.gy - half, y1 = item.gy + half;

      const b0 = project(x0, y0, 0), b1 = project(x1, y0, 0), b2 = project(x1, y1, 0), b3 = project(x0, y1, 0);
      const t0 = project(x0, y0, height), t1 = project(x1, y0, height), t2 = project(x1, y1, height), t3 = project(x0, y1, height);

      const drawFace = (pts: [number, number, number][], shade: number, stroke = false) => {
        ctx.beginPath();
        ctx.moveTo(pts[0][0], pts[0][1]);
        for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
        ctx.closePath();
        ctx.fillStyle = rgbStr(baseColor, shade, c.id === selectedCellId ? 1 : 0.94);
        ctx.fill();
        if (stroke) {
          ctx.strokeStyle = c.id === selectedCellId ? '#ffffff' : isDark ? 'rgba(255,255,255,0.12)' : 'rgba(15,23,42,0.12)';
          ctx.lineWidth = c.id === selectedCellId ? 2 : 0.6;
          ctx.stroke();
        }
      };

      // Draw visible side faces
      drawFace([b0, b1, t1, t0], 0.64);
      drawFace([b1, b2, t2, t1], 0.52);
      drawFace([b2, b3, t3, t2], 0.72);
      drawFace([b3, b0, t0, t3], 0.60);
      // Top roof face (brightest under daytime sun)
      drawFace([t0, t1, t2, t3], isDay ? 1.0 + 0.14 * sunElev : 0.88, true);

      const topC = project(item.gx, item.gy, height);
      hits.push({ id: c.id, cx: topC[0], cy: topC[1], r: scale * 0.52 });

      // Crisp tree/park canopy dome sitting on cooled cells
      if (applied === 'tree' || applied === 'pocket_park') {
        const canopy = project(item.gx, item.gy, height + 0.42);
        ctx.beginPath();
        ctx.arc(canopy[0], canopy[1], applied === 'pocket_park' ? scale * 0.34 : scale * 0.25, 0, Math.PI * 2);
        ctx.fillStyle = applied === 'pocket_park' ? '#0d9488' : '#10b981';
        ctx.fill();
        ctx.strokeStyle = '#ffffff';
        ctx.lineWidth = 1.1;
        ctx.stroke();
      }
    }

    hitPolysRef.current = hits;

    // Subtle HUD hint inside canvas
    ctx.fillStyle = isDark ? 'rgba(241,245,249,0.75)' : 'rgba(17,24,39,0.72)';
    ctx.font = '600 11px "JetBrains Mono", monospace';
    const sunStatus = isDay ? `SUN ${String(hour).padStart(2, '0')}:00 IST (ALT ${Math.round(Math.max(0, sunElev) * 68)}°)` : `NIGHT ${String(hour).padStart(2, '0')}:00 IST`;
    ctx.fillText(`3D URBAN CANYON · ${sunStatus} · DRAG TO ORBIT · CLICK BLOCK`, w - 485, h - 22);
  };

  useEffect(() => {
    draw();
    const onResize = () => draw();
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, [cells, afterStates, placements, layer, hour, theme, selectedCellId]);

  return (
    <canvas
      ref={canvasRef}
      className="canyon-canvas"
      aria-label="Interactive 3D urban canyon heat visualization"
      onPointerDown={(e) => {
        dragRef.current = { active: true, x: e.clientX, y: e.clientY, moved: false };
      }}
      onPointerMove={(e) => {
        if (!dragRef.current.active) return;
        const dx = e.clientX - dragRef.current.x;
        const dy = e.clientY - dragRef.current.y;
        if (Math.abs(dx) > 2 || Math.abs(dy) > 2) dragRef.current.moved = true;
        dragRef.current.x = e.clientX;
        dragRef.current.y = e.clientY;
        yawRef.current += dx * 0.006;
        pitchRef.current = Math.max(0.26, Math.min(1.18, pitchRef.current + dy * 0.005));
        draw();
      }}
      onPointerUp={(e) => {
        const wasClick = !dragRef.current.moved;
        dragRef.current.active = false;
        if (!wasClick || !canvasRef.current) return;
        const rect = canvasRef.current.getBoundingClientRect();
        const mx = e.clientX - rect.left;
        const my = e.clientY - rect.top;
        // Search from front (end of painter list) backward
        const hits = hitPolysRef.current;
        for (let i = hits.length - 1; i >= 0; i--) {
          const hit = hits[i];
          if ((mx - hit.cx) ** 2 + (my - hit.cy) ** 2 <= hit.r ** 2) {
            onSelectCell(hit.id);
            break;
          }
        }
      }}
    />
  );
}
