import { useEffect, useState, type CSSProperties, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { Link } from 'react-router-dom';
import { animationOf, authorLine, dayMonth, hue, slug, type PaperSummary } from '../data';

export function TagLinks({ tags, max }: { tags: string[]; max?: number }) {
  const shown = max ? tags.slice(0, max) : tags;
  return (
    <div className="tags">
      {shown.map((t) => (
        <Link key={t} to={`/search?tag=${slug(t)}`} style={{ '--h': `var(--c${hue(t)})` } as CSSProperties}>
          {t}
        </Link>
      ))}
      {max && tags.length > max && <span className="muted">+{tags.length - max}</span>}
    </div>
  );
}

/** Agent-made animation, isolated in a sandboxed iframe (scripts only, opaque origin). */
const animCache = new Map<string, Promise<string>>();

/**
 * Width/height the animation asks for via `<meta name="dp-aspect" content="16:10">`, clamped to 4:3–2:1
 * (same rule as backend/app/domain/submission.py). Older animations without it get 16:10.
 */
export function animationAspect(html: string): number {
  const tag = html.match(/<meta\b[^>]*\bname\s*=\s*["']?dp-aspect\b[^>]*>/i)?.[0];
  const m = tag?.match(/\bcontent\s*=\s*["']\s*(\d+(?:\.\d+)?)\s*[:/]\s*(\d+(?:\.\d+)?)\s*["']/i);
  const r = m ? Number(m[1]) / Number(m[2]) : NaN;
  return Number.isFinite(r) ? Math.min(2, Math.max(4 / 3, r)) : 16 / 10;
}

/**
 * The agent's animation in an opaque-origin sandbox. The box takes the full width it is given and its
 * height follows the animation's declared aspect ratio, so it scales with the screen instead of a fixed size.
 */
export function AnimationFrame({ src, title }: { src: string; title: string }) {
  const theme = useTheme();
  const [html, setHtml] = useState<string | null>(null);
  useEffect(() => {
    if (!animCache.has(src)) animCache.set(src, fetch(src).then((r) => r.text()));
    let alive = true;
    animCache.get(src)!.then((t) => alive && setHtml(t));
    return () => {
      alive = false;
    };
  }, [src]);
  if (html === null) return null;
  // The page theme is injected as a class on <html>.
  const doc = html.replace(/<html([^>]*)>/, `<html$1 class="${theme}">`);
  return (
    <div className="anim-box" style={{ aspectRatio: String(animationAspect(html)) }}>
      <iframe key={theme} srcDoc={doc} title={title} sandbox="allow-scripts" />
    </div>
  );
}

/** Current effective theme; re-renders when the toggle fires `themechange`. */
export function useTheme(): 'light' | 'dark' {
  const read = () =>
    (document.documentElement.dataset.theme as 'light' | 'dark' | undefined) ??
    (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  const [theme, setTheme] = useState(read);
  useEffect(() => {
    const on = () => setTheme(read());
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    window.addEventListener('themechange', on);
    mq.addEventListener('change', on);
    return () => {
      window.removeEventListener('themechange', on);
      mq.removeEventListener('change', on);
    };
  }, []);
  return theme;
}

export function PaperEntry({ p, index, showDate }: { p: PaperSummary; index: number; showDate?: boolean }) {
  const anim = animationOf(p);
  return (
    <article
      className="entry reveal"
      style={{ animationDelay: `${Math.min(index, 8) * 45}ms`, '--h': `var(--c${hue(p.tags[0] ?? p.id)})` } as CSSProperties}
    >
      <div className="entry-num">
        {String(index + 1).padStart(2, '0')}
      </div>
      <div>
        <h2>
          <Link to={`/paper/${p.id}`}>{p.title}</Link>
        </h2>
        <div className="meta">
          <span>{authorLine(p)}</span>
          {showDate && <span>{dayMonth(p.date)}</span>}
          <span className="upvote">▲ {p.upvotes}</span>
        </div>
        <p>{p.summary}</p>
        <TagLinks tags={p.tags} max={5} />
      </div>
      {anim ? (
        <Link to={`/paper/${p.id}#idea`} className="thumb" aria-label="Xem animation">
          <AnimationFrame src={anim.src} title={`Animation: ${p.title}`} />
          <span className="thumb-label">▶ animation</span>
        </Link>
      ) : (
        <div className="thumb empty">chưa có animation</div>
      )}
    </article>
  );
}

export function Sparkline({ values, width = 84, height = 22 }: { values: number[]; width?: number; height?: number }) {
  const max = Math.max(1, ...values);
  const step = values.length > 1 ? width / (values.length - 1) : width;
  const pts = values.map((v, i) => `${(i * step).toFixed(1)},${(height - 2 - (v / max) * (height - 4)).toFixed(1)}`).join(' ');
  return (
    <svg className="spark" width={width} height={height} aria-hidden="true">
      <polyline points={pts} fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinejoin="round" />
    </svg>
  );
}

/** Tiny toast for mock actions: `const [toast, show] = useToast();` */
export function useToast(): [ReactNode, (msg: string) => void] {
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => {
    if (!msg) return;
    const t = setTimeout(() => setMsg(null), 2400);
    return () => clearTimeout(t);
  }, [msg]);
  return [msg ? <div className="toast" role="status">{msg}</div> : null, setMsg];
}

/**
 * Side drawer rendered into <body>: a `position: fixed` element inside an ancestor with a transform
 * (e.g. the `.reveal` page animation) would otherwise be positioned and clipped relative to that ancestor.
 */
export function Drawer({ label, onClose, children }: { label: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return createPortal(
    <div className="drawer-wrap" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true" aria-label={label}>
        {children}
      </div>
    </div>,
    document.body,
  );
}
