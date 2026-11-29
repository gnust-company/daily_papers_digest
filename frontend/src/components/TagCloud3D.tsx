import { forceCenter, forceLink, forceManyBody, forceSimulation } from 'd3-force-3d';
import { hue } from '../data';
import { useEffect, useMemo, useRef } from 'react';

export interface CloudNode {
  id: string;
  count: number;
  size: number; // base font size in px
}
export interface CloudEdge {
  source: string;
  target: string;
  weight: number;
}

interface P3 {
  id: string;
  count: number;
  size: number;
  x: number;
  y: number;
  z: number;
}

interface Props {
  nodes: CloudNode[];
  edges: CloudEdge[];
  maxW: number;
  focus: string | null;
  onHover: (id: string | null) => void;
  onSelect: (id: string) => void;
  onOpen: (id: string) => void;
}

/** 3D force layout: co-occurring tags end up close together, normalised to a unit ball. */
function layout3d(nodes: CloudNode[], edges: CloudEdge[], maxW: number): P3[] {
  const sim: P3[] = nodes.map((n) => ({ ...n, x: 0, y: 0, z: 0 }));
  const links = edges.map((e) => ({ ...e }));
  forceSimulation(sim, 3)
    .force('link', forceLink(links).id((n: P3) => n.id).distance((e: CloudEdge) => 60 - 25 * (e.weight / maxW)).strength((e: CloudEdge) => 0.05 + 0.4 * (e.weight / maxW)))
    .force('charge', forceManyBody().strength(-60))
    .force('center', forceCenter(0, 0, 0))
    .stop()
    .tick(260);
  const r = Math.max(1e-6, ...sim.map((p) => Math.hypot(p.x, p.y, p.z)));
  // Push points outward a little so the cloud reads as a volume, not a dense core.
  for (const p of sim) {
    const d = Math.hypot(p.x, p.y, p.z) / r;
    const k = (0.5 + 0.5 * Math.sqrt(d)) / Math.max(d, 1e-6) / r;
    p.x *= k;
    p.y *= k;
    p.z *= k;
  }
  return sim;
}

export default function TagCloud3D({ nodes, edges, maxW, focus, onHover, onSelect, onOpen }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const points = useMemo(() => layout3d(nodes, edges, maxW), [nodes, edges, maxW]);

  // Mutable animation state lives in a ref so the rAF loop never re-renders React.
  const st = useRef({
    rotX: -0.25,
    rotY: 0,
    velY: 0.0018,
    dragging: false,
    lastX: 0,
    lastY: 0,
    moved: 0,
    mouse: null as null | { x: number; y: number },
    hover: null as string | null,
    lift: new Map<string, number>(),
    focus: null as string | null,
    hits: [] as { id: string; x: number; y: number; w: number; h: number; z: number }[],
  });
  st.current.focus = focus;

  const neighbors = useMemo(() => {
    const m = new Map<string, Set<string>>();
    for (const e of edges) {
      if (!m.has(e.source)) m.set(e.source, new Set());
      if (!m.has(e.target)) m.set(e.target, new Set());
      m.get(e.source)!.add(e.target);
      m.get(e.target)!.add(e.source);
    }
    return m;
  }, [edges]);

  useEffect(() => {
    const canvas = canvasRef.current!;
    const ctx = canvas.getContext('2d')!;
    const s = st.current;
    let raf = 0;
    let W = 0;
    let H = 0;
    let colors = { ink: '#000', ink3: '#888', accent: '#a3462b', surface: '#fff', pal: ['#a3462b'] };

    const readColors = () => {
      const cs = getComputedStyle(document.documentElement);
      colors = {
        ink: cs.getPropertyValue('--ink').trim(),
        ink3: cs.getPropertyValue('--ink-3').trim(),
        accent: cs.getPropertyValue('--accent').trim(),
        surface: cs.getPropertyValue('--surface').trim(),
        pal: [1, 2, 3, 4, 5].map((i) => cs.getPropertyValue(`--c${i}`).trim()),
      };
    };
    readColors();
    const resize = () => {
      const dpr = window.devicePixelRatio || 1;
      W = canvas.clientWidth;
      H = canvas.clientHeight;
      canvas.width = W * dpr;
      canvas.height = H * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    window.addEventListener('themechange', readColors);
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    mq.addEventListener('change', readColors);

    const frame = () => {
      const active = s.focus ?? s.hover;
      // Ease rotation down while the user is looking at a word, back up afterwards.
      if (!s.dragging) {
        const target = s.hover ? 0 : 0.0018;
        s.velY += (target - s.velY) * 0.06;
        s.rotY += s.velY;
      }
      // Ellipsoid that follows the wide canvas.
      const Rx = W * 0.4;
      const Ry = H * 0.36;
      const cx = W / 2;
      const cy = H / 2 + 14;
      const camera = 2.6;
      const cyR = Math.cos(s.rotY), syR = Math.sin(s.rotY), cxR = Math.cos(s.rotX), sxR = Math.sin(s.rotX);

      // Tween each word's "lift" towards 1 when it is the active word.
      for (const p of points) {
        const want = p.id === active ? 1 : 0;
        const cur = s.lift.get(p.id) ?? 0;
        s.lift.set(p.id, cur + (want - cur) * 0.14);
      }

      const proj = points.map((p) => {
        const x1 = p.x * cyR + p.z * syR;
        const z1 = -p.x * syR + p.z * cyR;
        const y2 = p.y * cxR - z1 * sxR;
        const z2 = p.y * sxR + z1 * cxR;
        const lift = s.lift.get(p.id) ?? 0;
        const z = z2 + lift * (1.4 - z2); // lifted words sort to the front
        const f0 = camera / (camera - z2);
        // Position stays at the resting projection so the word does not slide away from the cursor.
        return { p, sx: cx + x1 * Rx * f0, sy: cy + y2 * Ry * f0, z, f0, lift };
      });
      const pos = new Map(proj.map((q) => [q.p.id, q]));
      const near = active ? neighbors.get(active) : undefined;
      const tint = (id: string) => colors.pal[hue(id) - 1] ?? colors.ink;

      ctx.clearRect(0, 0, W, H);

      // Edges first, faint, depth-faded; the active word's edges in accent.
      ctx.lineCap = 'round';
      for (const e of edges) {
        const a = pos.get(e.source), b = pos.get(e.target);
        if (!a || !b) continue;
        const on = active && (e.source === active || e.target === active);
        if (active && !on) continue;
        const depth = ((a.z + b.z) / 2 + 1) / 2;
        ctx.strokeStyle = on ? tint(active!) : colors.ink3;
        ctx.globalAlpha = on ? 0.25 + 0.6 * (e.weight / maxW) : (0.04 + 0.22 * (e.weight / maxW)) * (0.3 + 0.7 * depth);
        ctx.lineWidth = on ? 0.8 + 2.4 * (e.weight / maxW) : 0.5 + 1.5 * (e.weight / maxW);
        ctx.beginPath();
        ctx.moveTo(a.sx, a.sy);
        ctx.lineTo(b.sx, b.sy);
        ctx.stroke();
      }

      // Words back-to-front so nearer (and lifted) words paint on top.
      proj.sort((a, b) => a.z - b.z);
      s.hits = [];
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      for (const q of proj) {
        const { p, f0, lift } = q;
        const depth = (q.z + 1) / 2;
        // Shrink type on narrow canvases so big words stay inside the frame.
        const k = Math.min(1, Math.max(0.55, W / 860));
        const rest = p.size * k * (0.45 + 0.6 * f0);
        const lifted = Math.min(46 * k + 6, Math.max(20, p.size * k * 1.35));
        const size = rest + (lifted - rest) * lift;
        const isActive = p.id === active;
        const isNear = near?.has(p.id);
        let alpha = 0.1 + 0.9 * Math.pow(Math.max(0, Math.min(1, depth)), 1.4);
        if (active && !isActive && !isNear) alpha *= 0.18;
        if (isNear) alpha = Math.max(alpha, 0.9);
        ctx.globalAlpha = Math.min(1, alpha + lift);
        ctx.font = `${isActive || size > 22 ? 600 : 500} ${size.toFixed(1)}px Newsreader, Georgia, serif`;
        if (isActive) {
          // Keep the lifted word fully inside the canvas.
          const tw = ctx.measureText(p.id).width;
          q.sx = Math.max(tw / 2 + 18, Math.min(W - tw / 2 - 18, q.sx));
          q.sy = Math.max(size + 40, Math.min(H - size - 30, q.sy));
          // A soft plate behind the lifted word keeps it legible over the cloud.
          const w = ctx.measureText(p.id).width;
          ctx.fillStyle = colors.surface;
          ctx.globalAlpha = 0.85 * lift;
          ctx.beginPath();
          ctx.roundRect(q.sx - w / 2 - 12, q.sy - size * 0.7, w + 24, size * 1.4, 8);
          ctx.fill();
          ctx.globalAlpha = 1;
        }
        ctx.fillStyle = tint(p.id);
        ctx.fillText(p.id, q.sx, q.sy);
        if (isActive) {
          ctx.font = `500 ${Math.max(12, size * 0.38).toFixed(1)}px "Be Vietnam Pro", system-ui, sans-serif`;
          ctx.fillStyle = colors.ink3;
          ctx.globalAlpha = lift;
          ctx.fillText(`${p.count} bài`, q.sx, q.sy + size * 0.95);
        }
        const w = ctx.measureText(p.id).width;
        s.hits.push({ id: p.id, x: q.sx, y: q.sy, w: Math.max(w, size * p.id.length * 0.45), h: size, z: q.z });
      }
      ctx.globalAlpha = 1;

      // Hit-test the frontmost word under the cursor.
      if (s.mouse && !s.dragging) {
        const { x, y } = s.mouse;
        let best: string | null = null;
        let bz = -Infinity;
        const inside = (h: (typeof s.hits)[number]) => Math.abs(x - h.x) <= h.w / 2 + 4 && Math.abs(y - h.y) <= h.h * 0.6;
        const cur = s.hits.find((h) => h.id === s.hover);
        if (cur && inside(cur)) {
          best = cur.id;
          bz = Infinity;
        }
        for (const h of s.hits) {
          if (inside(h) && h.z > bz) {
            best = h.id;
            bz = h.z;
          }
        }
        if (best !== s.hover) {
          s.hover = best;
          canvas.style.cursor = best ? 'pointer' : 'grab';
          onHover(best);
        }
      }
      raf = requestAnimationFrame(frame);
    };
    frame(); // first frame synchronously so the cloud is never blank

    const local = (e: PointerEvent) => {
      const r = canvas.getBoundingClientRect();
      return { x: e.clientX - r.left, y: e.clientY - r.top };
    };
    const down = (e: PointerEvent) => {
      s.dragging = true;
      s.moved = 0;
      s.lastX = e.clientX;
      s.lastY = e.clientY;
      canvas.setPointerCapture(e.pointerId);
      canvas.style.cursor = 'grabbing';
    };
    const move = (e: PointerEvent) => {
      s.mouse = local(e);
      if (!s.dragging) return;
      const dx = e.clientX - s.lastX, dy = e.clientY - s.lastY;
      s.moved += Math.abs(dx) + Math.abs(dy);
      s.rotY += dx * 0.006;
      s.rotX = Math.max(-1.2, Math.min(1.2, s.rotX + dy * 0.006));
      s.velY = dx * 0.0006;
      s.lastX = e.clientX;
      s.lastY = e.clientY;
    };
    const up = (e: PointerEvent) => {
      s.dragging = false;
      canvas.releasePointerCapture(e.pointerId);
      canvas.style.cursor = s.hover ? 'pointer' : 'grab';
      if (s.moved < 4 && s.hover) onSelect(s.hover);
    };
    const leave = () => {
      s.mouse = null;
      if (s.hover) {
        s.hover = null;
        onHover(null);
      }
    };
    const dbl = () => s.hover && onOpen(s.hover);
    canvas.addEventListener('pointerdown', down);
    canvas.addEventListener('pointermove', move);
    canvas.addEventListener('pointerup', up);
    canvas.addEventListener('pointerleave', leave);
    canvas.addEventListener('dblclick', dbl);
    canvas.style.cursor = 'grab';

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      window.removeEventListener('themechange', readColors);
      mq.removeEventListener('change', readColors);
      canvas.removeEventListener('pointerdown', down);
      canvas.removeEventListener('pointermove', move);
      canvas.removeEventListener('pointerup', up);
      canvas.removeEventListener('pointerleave', leave);
      canvas.removeEventListener('dblclick', dbl);
    };
  }, [points, edges, maxW, neighbors, onHover, onSelect, onOpen]);

  return <canvas ref={canvasRef} className="cloud-canvas" role="img" aria-label="Đám mây chủ đề 3D: kéo để xoay, di chuột lên chữ để xem chủ đề liên quan" />;
}
