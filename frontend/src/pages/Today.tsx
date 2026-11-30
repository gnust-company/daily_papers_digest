import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { PaperEntry } from '../components/Bits';
import { groupByDate, hue, isoDate, loadIndex, loadMeta, longDate, parseDate, slug, useLoad, type PaperSummary } from '../data';

const DAILY_TARGET = 10;
const WEEK = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];

/** Month calendar: days with a digest are links, the selected day is filled. */
function MonthCalendar({ counts, current, latest }: { counts: Map<string, number>; current: string; latest: string }) {
  const navigate = useNavigate();
  const meta = useLoad(loadMeta, []);
  const [month, setMonth] = useState(() => current.slice(0, 7));
  useEffect(() => {
    setMonth(current.slice(0, 7));
  }, [current]);

  const [y, m] = month.split('-').map(Number);
  const first = new Date(y, m - 1, 1);
  const daysIn = new Date(y, m, 0).getDate();
  const lead = (first.getDay() + 6) % 7; // Monday-first
  const cells: (string | null)[] = [...Array(lead).fill(null)];
  for (let d = 1; d <= daysIn; d++) cells.push(isoDate(new Date(y, m - 1, d)));

  const months = useMemo(() => [...new Set([...counts.keys()].map((d) => d.slice(0, 7)))].sort(), [counts]);
  const idx = months.indexOf(month);
  const monthDays = [...counts.entries()].filter(([d]) => d.startsWith(month));
  const monthPapers = monthDays.reduce((s, [, n]) => s + Math.min(n, DAILY_TARGET), 0);

  return (
    <div className="cal">
      <div className="cal-head">
        <span className="cal-title">Tháng {m}, {y}</span>
        <span className="cal-nav">
          <button
            aria-label="Tháng trước"
            title={idx <= 0 && meta ? `Trang chỉ lưu ${meta.window_days} ngày gần nhất` : 'Tháng trước'}
            disabled={idx <= 0}
            onClick={() => setMonth(months[idx - 1])}
          >‹</button>
          <button aria-label="Tháng sau" disabled={idx >= months.length - 1} onClick={() => setMonth(months[idx + 1])}>›</button>
        </span>
      </div>
      <div className="cal-grid">
        {WEEK.map((w) => (
          <span key={w} className="cal-wd">{w}</span>
        ))}
        {cells.map((d, i) => {
          if (!d) return <span key={`e${i}`} />;
          const n = counts.get(d);
          const day = parseDate(d).getDate();
          if (!n) return <span key={d} className="cal-day off">{day}</span>;
          return (
            <button
              key={d}
              className={`cal-day has ${d === current ? 'sel' : ''} ${d === latest ? 'latest' : ''}`}
              onClick={() => navigate(`/day/${d}`)}
              title={`${longDate(d)} · ${Math.min(n, DAILY_TARGET)} bài`}
            >
              {day}
              <i style={{ opacity: 0.35 + 0.65 * (Math.min(n, DAILY_TARGET) / DAILY_TARGET) }} />
            </button>
          );
        })}
      </div>
      <div className="cal-foot">
        <span>{monthDays.length} ngày · {monthPapers} bài</span>
        {current !== latest && <Link to="/">Mới nhất →</Link>}
      </div>
    </div>
  );
}

const hv = (n: number | string) => ({ '--h': `var(--c${typeof n === 'number' ? n : hue(n)})` }) as CSSProperties;

/** Right rail: the day's dominant topics, skipped papers, recent days. */
function DayRight({ papers, recent, counts, current }: { papers: PaperSummary[]; recent: string[]; counts: Map<string, number>; current: string }) {
  const topics = useMemo(() => {
    const m = new Map<string, number>();
    for (const p of papers) for (const t of p.tags) m.set(t, (m.get(t) ?? 0) + 1);
    return [...m.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 8);
  }, [papers]);
  const max = topics[0]?.[1] ?? 1;
  return (
    <>
      {topics.length > 0 && (
        <div className="rail-card">
          <h4>Chủ đề nổi bật <span className="muted">số bài</span></h4>
          <ul className="topic-bars">
            {topics.map(([t, n]) => (
              <li key={t} style={hv(t)}>
                <Link to={`/search?tag=${slug(t)}`} title={t}>
                  <span>{t}</span>
                  <b><i style={{ width: `${(n / max) * 100}%` }} /></b>
                  <em>{n}</em>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="rail-card">
        <h4>Các ngày gần đây</h4>
        <ul className="recent-days">
          {recent.map((d) => (
            <li key={d} className={d === current ? 'on' : ''}>
              <Link to={`/day/${d}`}>
                <span>{longDate(d)}</span>
                <em>{Math.min(counts.get(d) ?? 0, DAILY_TARGET)}</em>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}

export default function Today() {
  const { date } = useParams();
  const index = useLoad(loadIndex, []);
  const byDate = useMemo(() => (index ? groupByDate(index) : null), [index]);
  const counts = useMemo(() => new Map([...(byDate?.entries() ?? [])].map(([d, l]) => [d, l.length])), [byDate]);

  if (!byDate) return <div className="loading">Đang mở kệ sách…</div>;

  const dates = [...byDate.keys()].sort().reverse();
  const latest = dates[0];
  const current = date && byDate.has(date) ? date : latest;
  const papers = byDate.get(current)!.slice(0, DAILY_TARGET);
  const pos = dates.indexOf(current);
  const newer = dates[pos - 1];
  const older = dates[pos + 1];

  return (
    <div className="today">
      <aside className="day-rail">
        <MonthCalendar counts={counts} current={current} latest={latest} />
      </aside>
      <aside className="day-rail-right">
        <DayRight papers={papers} recent={dates.slice(0, 6)} counts={counts} current={current} />
      </aside>

      <section key={current} className="day-main">
        <header className="day-head reveal">
          <div className="day-kicker">
            <span className="kicker">Tuyển chọn hằng ngày · Hugging Face</span>
            <span className="day-step">
              {older ? <Link to={`/day/${older}`}>‹ Ngày trước</Link> : <span />}
              {newer && <Link to={`/day/${newer}`}>Ngày sau ›</Link>}
            </span>
          </div>
          <h1>{longDate(current)}</h1>
          <p className="day-lede">
            {papers.length} bài được upvote nhiều nhất trên Hugging Face hôm đó, mỗi bài kèm tóm tắt và animation minh hoạ ý tưởng.
          </p>
        </header>

        <div className="entry-list">
          {papers.map((p, i) => (
            <PaperEntry key={p.id} p={p} index={i} />
          ))}
        </div>

      </section>
    </div>
  );
}

