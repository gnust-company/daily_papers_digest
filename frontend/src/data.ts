import { useEffect, useState } from 'react';
import { ANIMATIONS as MOCK_ANIMATIONS } from './animations';
import { apiUrl, assetUrl } from './config';

// ---------------------------------------------------------------------------
// Types — mirror the v2 paper object the backend will serve.
// ---------------------------------------------------------------------------

export interface PaperSummary {
  id: string;
  title: string;
  date: string; // digest date (YYYY-MM-DD)
  upvotes: number;
  authors: string[];
  more_authors: boolean;
  tags: string[];
  summary: string;
  has_animation?: boolean;
}

export interface Paper {
  id: string;
  title: string;
  date: string;
  published: string;
  upvotes: number;
  authors: string[];
  tags: string[];
  links: { hf: string; arxiv: string; pdf: string; github: string | null; project?: string | null };
  main_problem: string;
  main_idea: string;
  analogy: string;
  main_results: string;
  conclusion: string;
  animation_caption?: string;
  has_animation?: boolean;
  legacy?: boolean;
}

export interface Tag {
  name: string;
  count: number;
  aliases: string[];
}

// ---------------------------------------------------------------------------
// Loaders. Default: the real API (/api, proxied by Vite in dev and by Caddy in
// production). `VITE_DATA=mock` reads static JSON from scripts/build_mock_data.py.
// ---------------------------------------------------------------------------

export const MOCK = import.meta.env.VITE_DATA === 'mock';
/**
 * Static site (GitHub Pages): JSON exported from Postgres by `dp-admin export-static`, covering
 * the last `window_days` digest days. The reader never calls the API.
 */
export const STATIC = import.meta.env.VITE_DATA === 'static';
const FILES = MOCK ? '/mock' : STATIC ? '/data' : null;
const file = (path: string) => assetUrl(`${FILES}${path}`);

export interface SiteMeta {
  window_days: number;
  start: string;
  end: string;
  generated_at: string;
}

let metaPromise: Promise<SiteMeta | null> | null = null;
/** Window of the static site; null when data comes from the live API (everything is there). */
export function loadMeta(): Promise<SiteMeta | null> {
  metaPromise ??= STATIC ? getJson<SiteMeta>(file('/meta.json')).catch(() => null) : Promise.resolve(null);
  return metaPromise;
}

let searchTextPromise: Promise<Record<string, string>> | null = null;
function loadSearchText(): Promise<Record<string, string>> {
  searchTextPromise ??= STATIC ? getJson<Record<string, string>>(file('/search.json')).catch(() => ({})) : Promise.resolve({});
  return searchTextPromise;
}

let indexPromise: Promise<PaperSummary[]> | null = null;
let tagsPromise: Promise<Tag[]> | null = null;
const paperCache = new Map<string, Promise<Paper>>();

async function getJson<T>(url: string): Promise<T> {
  const r = await fetch(apiUrl(url));
  if (!r.ok) throw new Error(`${r.status} ${url}`);
  return r.json();
}

export function loadIndex(): Promise<PaperSummary[]> {
  indexPromise ??= getJson<PaperSummary[]>(FILES ? file('/index.json') : '/api/papers/index').catch((e) => {
    indexPromise = null;
    throw e;
  });
  return indexPromise;
}

export function loadTags(): Promise<Tag[]> {
  tagsPromise ??= getJson<Tag[]>(FILES ? file('/tags.json') : '/api/tags');
  return tagsPromise;
}

export function loadPaper(id: string): Promise<Paper> {
  if (!paperCache.has(id)) {
    const p = getJson<Paper>(FILES ? file(`/papers/${id}.json`) : `/api/papers/${encodeURIComponent(id)}`);
    p.catch(() => paperCache.delete(id));
    paperCache.set(id, p);
  }
  return paperCache.get(id)!;
}

export interface SearchParams {
  q: string;
  tag?: string | null;
  start?: string | null; // YYYY-MM-DD, inclusive
  sort: string; // relevance | newest | upvotes
  limit: number;
  offset: number;
}

export interface SearchResult {
  total: number;
  items: PaperSummary[];
  tags: { name: string; count: number }[];
}

/**
 * Search. API: Postgres full-text search (accent/case-insensitive, prefix, every word must match).
 * Mock mode: the same semantics in the browser over the static index.
 */
export async function searchPapers(sp: SearchParams): Promise<SearchResult> {
  if (!FILES) {
    const qs = new URLSearchParams({ q: sp.q, sort: sp.sort, limit: String(sp.limit), offset: String(sp.offset) });
    if (sp.tag) qs.append('tag', sp.tag);
    if (sp.start) qs.set('start', sp.start);
    return getJson<SearchResult>(`/api/search?${qs}`);
  }
  const [index, text] = await Promise.all([loadIndex(), loadSearchText()]);
  const terms = fold(sp.q).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  const hits: { p: PaperSummary; score: number }[] = [];
  const seen = new Set<string>(); // a re-shown paper can appear on several days
  for (const p of index) {
    if (seen.has(p.id)) continue;
    if (sp.tag && !p.tags.includes(sp.tag)) continue;
    if (sp.start && p.date < sp.start) continue;
    const title = fold(p.title), tags = fold(p.tags.join(' '));
    const body = fold(`${p.summary} ${text[p.id] ?? ''} ${p.authors.join(' ')}`);
    let score = 0;
    for (const t of terms) {
      const s = (title.includes(t) ? 5 : 0) + (tags.includes(t) ? 3 : 0) + (body.includes(t) ? 1 : 0);
      if (!s) { score = -1; break; }
      score += s;
    }
    if (score >= 0) { hits.push({ p, score }); seen.add(p.id); }
  }
  if (sp.sort === 'upvotes') hits.sort((a, b) => b.p.upvotes - a.p.upvotes);
  else if (sp.sort === 'newest' || !terms.length) hits.sort((a, b) => b.p.date.localeCompare(a.p.date) || b.p.upvotes - a.p.upvotes);
  else hits.sort((a, b) => b.score - a.score || b.p.upvotes - a.p.upvotes);
  const counts = new Map<string, number>();
  for (const { p } of hits) for (const t of p.tags) counts.set(t, (counts.get(t) ?? 0) + 1);
  return {
    total: hits.length,
    items: hits.slice(sp.offset, sp.offset + sp.limit).map((h) => h.p),
    tags: [...counts].sort((a, b) => b[1] - a[1]).slice(0, 12).map(([name, count]) => ({ name, count })),
  };
}

/** Where a paper's animation lives (API: served as text, rendered via iframe srcdoc). */
export function animationOf(p: { id: string; has_animation?: boolean; animation_caption?: string }): { src: string; caption: string } | null {
  if (MOCK) return MOCK_ANIMATIONS[p.id] ?? null;
  if (STATIC) return p.has_animation ? { src: file(`/animations/${p.id}.txt`), caption: p.animation_caption ?? '' } : null;
  return p.has_animation ? { src: apiUrl(`/api/papers/${encodeURIComponent(p.id)}/animation`), caption: p.animation_caption ?? '' } : null;
}

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]): T | null {
  const [value, setValue] = useState<T | null>(null);
  useEffect(() => {
    let alive = true;
    setValue(null);
    fn().then((v) => alive && setValue(v));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return value;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const WEEKDAYS = ['Chủ nhật', 'Thứ hai', 'Thứ ba', 'Thứ tư', 'Thứ năm', 'Thứ sáu', 'Thứ bảy'];

export function parseDate(d: string): Date {
  const [y, m, day] = d.split('-').map(Number);
  return new Date(y, m - 1, day);
}

export function isoDate(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function longDate(d: string): string {
  const dt = parseDate(d);
  return `${WEEKDAYS[dt.getDay()]}, ${dt.getDate()} tháng ${dt.getMonth() + 1}`;
}

export function shortDate(d: string): string {
  const dt = parseDate(d);
  return `${dt.getDate()}/${dt.getMonth() + 1}/${dt.getFullYear()}`;
}

export function dayMonth(d: string): string {
  const dt = parseDate(d);
  return `${dt.getDate()}/${dt.getMonth() + 1}`;
}

export function authorLine(p: { authors: string[]; more_authors?: boolean }): string {
  const names = p.authors.slice(0, 3).join(', ');
  return p.more_authors || p.authors.length > 3 ? `${names} và cộng sự` : names;
}

/** Lowercase + strip Vietnamese diacritics, for accent-insensitive search. */
export function fold(s: string): string {
  return s
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .toLowerCase();
}

export function slug(tag: string): string {
  return encodeURIComponent(tag);
}

export function groupByDate(papers: PaperSummary[]): Map<string, PaperSummary[]> {
  const m = new Map<string, PaperSummary[]>();
  for (const p of papers) {
    if (!m.has(p.date)) m.set(p.date, []);
    m.get(p.date)!.push(p);
  }
  for (const list of m.values()) list.sort((a, b) => b.upvotes - a.upvotes);
  return m;
}

/** Stable palette slot (1..5) for a tag, so a topic keeps its colour everywhere. */
export function hue(tag: string): number {
  let h = 0;
  for (let i = 0; i < tag.length; i++) h = (h * 31 + tag.charCodeAt(i)) >>> 0;
  return (h % 5) + 1;
}
