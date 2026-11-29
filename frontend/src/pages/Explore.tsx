import { useCallback, useMemo, useState, type CSSProperties } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Sparkline } from '../components/Bits';
import TagCloud3D, { type CloudEdge, type CloudNode } from '../components/TagCloud3D';
import { dayMonth, hue, isoDate, loadIndex, parseDate, slug, useLoad, type PaperSummary } from '../data';

/** Monday-based week start for a date string. */
function weekKey(d: string): string {
  const dt = parseDate(d);
  dt.setDate(dt.getDate() - ((dt.getDay() + 6) % 7));
  return isoDate(dt);
}

function buildGraph(papers: PaperSummary[], topK: number, minW: number) {
  const counts = new Map<string, number>();
  for (const p of papers) for (const t of p.tags) counts.set(t, (counts.get(t) ?? 0) + 1);
  const top = [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, topK);
  const keep = new Set(top.map(([t]) => t));
  const max = top[0]?.[1] ?? 1;
  const min = top[top.length - 1]?.[1] ?? 1;
  const nodes: CloudNode[] = top.map(([id, count]) => {
    const k = max === min ? 1 : (Math.sqrt(count) - Math.sqrt(min)) / (Math.sqrt(max) - Math.sqrt(min));
    return { id, count, size: 12 + k * 24 };
  });

  const pair = new Map<string, number>();
  for (const p of papers) {
    const ts = p.tags.filter((t) => keep.has(t));
    for (let i = 0; i < ts.length; i++)
      for (let j = i + 1; j < ts.length; j++) {
        const key = ts[i] < ts[j] ? `${ts[i]}\u0000${ts[j]}` : `${ts[j]}\u0000${ts[i]}`;
        pair.set(key, (pair.get(key) ?? 0) + 1);
      }
  }
  const edges: CloudEdge[] = [...pair.entries()]
    .filter(([, w]) => w >= minW)
    .map(([k, weight]) => {
      const [source, target] = k.split('\u0000');
      return { source, target, weight };
    });
  const maxW = Math.max(1, ...edges.map((e) => e.weight));
  return { nodes, edges, maxW, counts };
}

export default function Explore() {
  const index = useLoad(loadIndex, []);
  const navigate = useNavigate();

  const weeks = useMemo(() => {
    if (!index) return [];
    const m = new Map<string, number>();
    for (const p of index) m.set(weekKey(p.date), (m.get(weekKey(p.date)) ?? 0) + 1);
    return [...m.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [index]);

  const [range, setRange] = useState<[number, number] | null>(null);
  const [topK, setTopK] = useState(50);
  const [minW, setMinW] = useState(3);
  const [hover, setHover] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);

  const n = weeks.length;
  const [lo, hi] = range ?? [Math.max(0, n - 13), n - 1];
  const startDate = weeks[lo]?.[0];
  const endWeek = weeks[hi]?.[0];
  const endDate = endWeek ? isoDate(new Date(parseDate(endWeek).getTime() + 6 * 864e5)) : undefined;

  const inRange = useMemo(
    () => (index && startDate && endDate ? index.filter((p) => p.date >= startDate && p.date <= endDate) : []),
    [index, startDate, endDate],
  );
  const graph = useMemo(() => buildGraph(inRange, topK, minW), [inRange, topK, minW]);

  // Rising topics: share in this window vs the previous window of equal length.
  const rising = useMemo(() => {
    if (!index || !startDate) return [];
    const span = hi - lo + 1;
    const prevStart = weeks[Math.max(0, lo - span)]?.[0];
    const prev = index.filter((p) => p.date >= prevStart && p.date < startDate);
    const pc = new Map<string, number>();
    for (const p of prev) for (const t of p.tags) pc.set(t, (pc.get(t) ?? 0) + 1);
    return [...graph.counts.entries()]
      .filter(([, c]) => c >= 6)
      .map(([t, c]) => {
        const a = c / Math.max(1, inRange.length);
        const b = (pc.get(t) ?? 0) / Math.max(1, prev.length);
        return { t, c, delta: b === 0 ? 3 : a / b - 1 };
      })
      .sort((x, y) => y.delta - x.delta)
      .slice(0, 6);
  }, [index, graph, inRange, weeks, lo, hi, startDate]);

  const focus = pinned ?? hover;
  const onHover = useCallback((id: string | null) => setHover(id), []);
  const onSelect = useCallback((id: string) => setPinned((p) => (p === id ? null : id)), []);
  const onOpen = useCallback((id: string) => navigate(`/search?tag=${slug(id)}`), [navigate]);

  const topPapers = useMemo(() => {
    const list = focus ? inRange.filter((p) => p.tags.includes(focus)) : inRange;
    return [...list].sort((a, b) => b.upvotes - a.upvotes).slice(0, 8);
  }, [inRange, focus]);

  const focusSeries = useMemo(() => {
    if (!focus || !index) return [];
    return weeks.slice(lo, hi + 1).map(([w]) => {
      const end = isoDate(new Date(parseDate(w).getTime() + 6 * 864e5));
      return index.filter((p) => p.date >= w && p.date <= end && p.tags.includes(focus)).length;
    });
  }, [focus, index, weeks, lo, hi]);

  if (!index) return <div className="loading">Đang vẽ bản đồ chủ đề…</div>;

  const maxWeek = Math.max(...weeks.map((w) => w[1]));
  const presets: [string, number][] = [['4 tuần', 4], ['3 tháng', 13], ['6 tháng', 26], ['Tất cả', n]];
  const span = hi - lo + 1;
  const monthTicks = weeks.filter(([w], i) => i === 0 || w.slice(5, 7) !== weeks[i - 1][0].slice(5, 7));

  return (
    <div className="reveal">
      <div className="explore-top">
      <header className="explore-head">
        <div>
          <div className="kicker">Bản đồ chủ đề</div>
          <h1>Các chủ đề đang nói chuyện với nhau</h1>
          <p>
            Chữ càng to, chủ đề càng xuất hiện nhiều trong khoảng thời gian đã chọn. Hai chủ đề được nối khi cùng nằm trong một bài; nét càng đậm, càng nhiều bài chung.
          </p>
        </div>
      </header>

      <div className="timeline">
        <div className="timeline-top">
          <div className="range-label">
            {startDate && dayMonth(startDate)} – {endDate && dayMonth(endDate)}
            <span className="muted" style={{ fontFamily: 'var(--sans)', fontSize: 13, marginLeft: 12 }}>
              {inRange.length} bài · {graph.counts.size} chủ đề
            </span>
          </div>
          <div className="seg">
            {presets.map(([label, w]) => (
              <button key={label} className={span === Math.min(w, n) && hi === n - 1 ? 'on' : ''} onClick={() => setRange([Math.max(0, n - w), n - 1])}>
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="hist">
          {weeks.map(([w, c], i) => (
            <div key={w} className={`bar ${i >= lo && i <= hi ? 'in' : ''}`} style={{ height: `${(c / maxWeek) * 100}%` }} title={`Tuần ${dayMonth(w)}: ${c} bài`} />
          ))}
        </div>
        <div className="range">
          <div className="range-track" />
          <div className="range-fill" style={{ left: `${(lo / (n - 1)) * 100}%`, right: `${100 - (hi / (n - 1)) * 100}%` }} />
          <input type="range" min={0} max={n - 1} value={lo} aria-label="Tuần bắt đầu" onChange={(e) => setRange([Math.min(+e.target.value, hi), hi])} />
          <input type="range" min={0} max={n - 1} value={hi} aria-label="Tuần kết thúc" onChange={(e) => setRange([lo, Math.max(+e.target.value, lo)])} />
        </div>
        <div className="months">
          {monthTicks.map(([w]) => (
            <span key={w}>T{+w.slice(5, 7)}</span>
          ))}
        </div>
      </div>
      </div>

      <div className="explore-body">
        <div className="graph-card">
          <div className="graph-tools">
            <label>
              Số chủ đề <input type="range" min={20} max={150} step={5} value={topK} onChange={(e) => setTopK(+e.target.value)} /> <span className="mono">{topK}</span>
            </label>
            <label>
              Nối khi chung ≥ <input type="range" min={1} max={12} value={minW} onChange={(e) => setMinW(+e.target.value)} /> <span className="mono">{minW}</span> bài
            </label>
            {pinned && (
              <button className="btn ghost" style={{ height: 26, marginLeft: 'auto' }} onClick={() => setPinned(null)}>
                Bỏ chọn “{pinned}” ×
              </button>
            )}
          </div>
          <TagCloud3D nodes={graph.nodes} edges={graph.edges} maxW={graph.maxW} focus={pinned} onHover={onHover} onSelect={onSelect} onOpen={onOpen} />
          <div className="graph-legend">Kéo để xoay · di chuột lên chữ để nổi lên · bấm để giữ · bấm đúp để tra cứu</div>
        </div>

        <div className="side-col">
          {focus && (
            <div className="panel">
              <h4>
                <span style={{ color: `var(--c${hue(focus)})`, fontFamily: 'var(--serif)', fontSize: 21, fontWeight: 500 }}>{focus}</span>
                <span className="mono">{graph.counts.get(focus)} bài</span>
              </h4>
              <div style={{ color: `var(--c${hue(focus)})` }}>
                <Sparkline values={focusSeries} width={280} height={36} />
              </div>
              <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>Số bài mỗi tuần trong khoảng đã chọn</div>
            </div>
          )}
          <div className="panel">
            <h4>
              <span>{focus ? `Đứng đầu trong “${focus}”` : 'Đứng đầu trong khoảng này'}</span>
              <span className="muted">upvote</span>
            </h4>
            <ol className="rank">
              {topPapers.map((p) => (
                <li key={p.id}>
                  <Link to={`/paper/${p.id}`}>{p.title}</Link>
                  <span className="upvote">{p.upvotes}</span>
                </li>
              ))}
            </ol>
          </div>
          <div className="panel">
            <h4>
              <span>Chủ đề nổi lên</span>
              <span className="muted">so với kỳ trước</span>
            </h4>
            <ul className="rising">
              {rising.map((r) => (
                <li key={r.t} style={{ '--h': `var(--c${hue(r.t)})` } as CSSProperties}>
                  <a href="#" onClick={(e) => { e.preventDefault(); setPinned(r.t); }}>{r.t}</a>
                  <span className="delta">{r.delta >= 3 ? 'mới' : `+${Math.round(r.delta * 100)}%`}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
