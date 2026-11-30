import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { TagLinks } from '../components/Bits';
import {
  authorLine,
  fold,
  hue,
  isoDate,
  loadIndex,
  loadMeta,
  parseDate,
  searchPapers,
  shortDate,
  useLoad,
  type PaperSummary,
  type SearchResult,
} from '../data';

const PAGE = 30;

/** Highlight query terms (and their prefixes, as the server matches them), accent-insensitively. */
function highlight(text: string, terms: string[]): ReactNode {
  if (!terms.length) return text;
  const folded = fold(text);
  const marks: [number, number][] = [];
  for (const t of terms) {
    let i = folded.indexOf(t);
    while (i >= 0) {
      marks.push([i, i + t.length]);
      i = folded.indexOf(t, i + t.length);
    }
  }
  if (!marks.length) return text;
  marks.sort((a, b) => a[0] - b[0]);
  const out: ReactNode[] = [];
  let pos = 0;
  marks.forEach(([s, e], k) => {
    if (s < pos) return;
    out.push(text.slice(pos, s), <mark key={k}>{text.slice(s, e)}</mark>);
    pos = e;
  });
  out.push(text.slice(pos));
  return out;
}

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

const PERIODS: [string, string][] = [['7', '7 ngày'], ['30', '30 ngày'], ['90', '90 ngày'], ['all', 'Tất cả']];
const SORTS: [string, string][] = [['relevance', 'Liên quan'], ['upvotes', 'Upvote'], ['newest', 'Mới nhất']];

export default function Search() {
  const index = useLoad(loadIndex, []);
  const meta = useLoad(loadMeta, []);
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(params.get('q') ?? '');
  const query = useDebounced(q.trim(), 220);
  const tag = params.get('tag');
  const period = params.get('period') ?? 'all';
  const sort = params.get('sort') ?? 'relevance';
  const inputRef = useRef<HTMLInputElement>(null);
  const [res, setRes] = useState<SearchResult | null>(null);
  const [items, setItems] = useState<PaperSummary[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const setParam = (k: string, v: string | null) => {
    const next = new URLSearchParams(params);
    if (v === null || v === '') next.delete(k);
    else next.set(k, v);
    setParams(next, { replace: true });
  };

  // Period is relative to the newest catalogued day, so "7 ngày" still means a week of papers after downtime.
  const latest = index?.[0]?.date;
  let start: string | null = null;
  if (latest && period !== 'all') {
    const d = parseDate(latest);
    d.setDate(d.getDate() - Number(period));
    start = isoDate(d);
  }

  const reqId = useRef(0);
  const fetchPage = (offset: number) => {
    const id = ++reqId.current;
    setBusy(true);
    searchPapers({ q: query, tag, start, sort, limit: PAGE, offset })
      .then((r) => {
        if (id !== reqId.current) return; // a newer query won
        setErr(null);
        setRes(r);
        setItems((prev) => (offset ? [...prev, ...r.items] : r.items));
      })
      .catch((e) => id === reqId.current && setErr(String(e)))
      .finally(() => id === reqId.current && setBusy(false));
  };

  useEffect(() => {
    if (period !== 'all' && !latest) return; // wait for the index to resolve the date window
    fetchPage(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, tag, start, sort]);

  const terms = fold(query).split(/[^\p{L}\p{N}]+/u).filter((t) => t.length > 1);
  const facets = (res?.tags ?? []).filter((t) => t.name !== tag);
  const total = res?.total ?? 0;

  return (
    <div className="reveal">
      <header className="search-head">
        <div className="kicker">Tra cứu</div>
        <h1>Tìm trong {index ? index.length.toLocaleString('vi-VN') : '…'} bài đã biên mục</h1>
        <div className="search-box">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" style={{ color: 'var(--ink-3)' }}><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
          <input
            ref={inputRef}
            value={q}
            placeholder="mamba humanoid, khuếch tán video, Zeyu Zhang…"
            onChange={(e) => { setQ(e.target.value); setParam('q', e.target.value); }}
            aria-label="Từ khoá"
          />
          {q && <button className="btn ghost" onClick={() => { setQ(''); setParam('q', null); }}>Xoá</button>}
        </div>
      </header>

      <div className="search-body">
        <aside className="search-side">
          <div className="rail-card">
            <h4>Thời gian</h4>
            <div className="seg full">
              {PERIODS.map(([v, label]) => (
                <button key={v} className={period === v ? 'on' : ''} onClick={() => setParam('period', v === 'all' ? null : v)}>{label}</button>
              ))}
            </div>
            <h4 style={{ marginTop: 14 }}>Sắp xếp</h4>
            <div className="seg full">
              {SORTS.map(([v, label]) => (
                <button key={v} className={sort === v ? 'on' : ''} onClick={() => setParam('sort', v === 'relevance' ? null : v)}>{label}</button>
              ))}
            </div>
          </div>
        </aside>
        <aside className="search-side-right">
          <div className="rail-card">
            <h4>Lọc theo chủ đề <span className="muted">trong kết quả</span></h4>
            {tag && (
              <button className="pill on" style={{ marginBottom: 10 }} onClick={() => setParam('tag', null)}>
                #{tag} ×
              </button>
            )}
            <ul className="topic-bars">
              {facets.map(({ name, count }) => (
                <li key={name} style={{ '--h': `var(--c${hue(name)})` } as CSSProperties}>
                  <a href="#" onClick={(e) => { e.preventDefault(); setParam('tag', name); }} title={name}>
                    <span>{name}</span>
                    <b><i style={{ width: `${(count / (facets[0]?.count ?? 1)) * 100}%` }} /></b>
                    <em>{count}</em>
                  </a>
                </li>
              ))}
            </ul>
          </div>
        </aside>
        <div className="results" aria-busy={busy}>
          <div className="muted" style={{ fontSize: 13, margin: '8px 0 6px' }}>
            {res ? `${total.toLocaleString('vi-VN')} kết quả` : 'Đang tìm…'}
            {meta && <span title="Bài cũ hơn vẫn được lưu, chỉ không đưa lên trang này"> · trong {meta.window_days} ngày gần nhất</span>}
          </div>
          {err && <p className="form-err">Không gọi được máy chủ tìm kiếm: {err}</p>}
          {items.map((p) => (
            <article className="result" key={p.id}>
              <h3>
                <Link to={`/paper/${p.id}`}>{highlight(p.title, terms)}</Link>
              </h3>
              <div className="meta">
                <span>{highlight(authorLine(p), terms)}</span>
                <span>{shortDate(p.date)}</span>
                <span className="upvote">▲ {p.upvotes}</span>
              </div>
              <p>{highlight(p.summary, terms)}</p>
              <TagLinks tags={p.tags} max={6} />
            </article>
          ))}
          {total > items.length && (
            <button className="more-btn" disabled={busy} onClick={() => fetchPage(items.length)}>
              Xem thêm {Math.min(PAGE, total - items.length)} bài
            </button>
          )}
          {res && !total && (
            <div className="loading" style={{ padding: '60px 0' }}>
              Không có bài nào khớp. Thử bỏ bớt từ khoá hoặc bộ lọc.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
