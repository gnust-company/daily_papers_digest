import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AnimationFrame, TagLinks } from '../components/Bits';
import { STATIC, animationOf, loadIndex, loadPaper, shortDate, useLoad, type Paper } from '../data';
import { md } from '../markdown';

const SECTIONS = [
  { id: 'problem', label: 'Vấn đề' },
  { id: 'idea', label: 'Ý tưởng chính' },
  { id: 'results', label: 'Kết quả' },
  { id: 'conclusion', label: 'Kết luận & hướng tiếp' },
];

/**
 * Related URLs. All derived server-side from the arXiv ID plus the HF
 * daily_papers payload (githubRepo, projectPage), never sent by the agent.
 */
function paperLinks(p: Paper) {
  const out: { label: string; href: string; ico: string; c: number }[] = [
    { label: 'arXiv', href: p.links.arxiv, ico: 'aX', c: 1 },
    { label: 'Bản HTML', href: `https://arxiv.org/html/${p.id}`, ico: '</>', c: 5 },
    { label: 'PDF', href: p.links.pdf, ico: 'PDF', c: 1 },
    { label: 'Hugging Face', href: p.links.hf, ico: 'HF', c: 3 },
  ];
  if (p.links.github) out.push({ label: 'GitHub', href: p.links.github, ico: 'GH', c: 4 });
  if (p.links.project) out.push({ label: 'Trang dự án', href: p.links.project, ico: 'WWW', c: 2 });
  out.push(
    { label: 'alphaXiv', href: `https://www.alphaxiv.org/abs/${p.id}`, ico: 'αX', c: 2 },
    { label: 'Semantic Scholar', href: `https://www.semanticscholar.org/arxiv/${p.id}`, ico: 'S2', c: 5 },
  );
  return out;
}

function Prose({ src }: { src: string }) {
  return <div className="prose" dangerouslySetInnerHTML={{ __html: md(src) }} />;
}

export default function PaperPage() {
  const { id = '' } = useParams();
  // null = still loading, undefined = not found
  const paper = useLoad(() => loadPaper(id).catch(() => undefined), [id]);
  const index = useLoad(loadIndex, []);
  const [active, setActive] = useState('problem');
  const [replay, setReplay] = useState(0);

  // Highlight the section currently in view in the table of contents.
  useEffect(() => {
    if (!paper) return;
    const els = SECTIONS.map((s) => document.getElementById(s.id)).filter(Boolean) as HTMLElement[];
    const io = new IntersectionObserver(
      (entries) => {
        const vis = entries.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (vis[0]) setActive(vis[0].target.id);
      },
      { rootMargin: '-80px 0px -60% 0px' },
    );
    els.forEach((el) => io.observe(el));
    if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
    return () => io.disconnect();
  }, [paper]);

  const related = useMemo(() => {
    if (!paper || !index) return [];
    const mine = new Set(paper.tags);
    return index
      .filter((p) => p.id !== paper.id)
      .map((p) => ({ p, score: p.tags.filter((t) => mine.has(t)).length }))
      .filter((x) => x.score >= 2)
      .sort((a, b) => b.score - a.score || b.p.upvotes - a.p.upvotes)
      .slice(0, 5)
      .map((x) => x.p);
  }, [paper, index]);

  // Static site only carries the last N digest days: older (or unknown) arXiv ids go to the paper's
  // Hugging Face page, which links to arXiv, PDF and code.
  const outside = STATIC && paper === undefined && /^\d{4}\.\d{4,5}(v\d+)?$/.test(id);
  useEffect(() => {
    if (outside) window.location.replace(`https://huggingface.co/papers/${id}`);
  }, [outside, id]);

  if (paper === null) return <div className="loading">Đang mở sách…</div>;
  if (outside) return <div className="loading">Bài này nằm ngoài khoảng thời gian của trang, đang chuyển sang Hugging Face…</div>;
  if (!paper) return <div className="loading">Không tìm thấy bài này trong thư viện.</div>;

  const anim = animationOf(paper);
  const links = paperLinks(paper);

  return (
    <div className="paper">
      <aside className="paper-toc">
        <div className="rail-card">
          <h4>Mục lục</h4>
          <ul className="toc">
            {SECTIONS.map((s) => (
              <li key={s.id}>
                <a href={`#${s.id}`} className={active === s.id ? 'on' : ''}>{s.label}</a>
              </li>
            ))}
          </ul>
        </div>
      </aside>
      <article className="reveal">
        <header className="paper-head">
          <div className="kicker">
            arXiv {paper.id} · biên mục {shortDate(paper.date)} · <span className="upvote">▲ {paper.upvotes}</span>
          </div>
          <h1>{paper.title}</h1>
          <div className="authors">{paper.authors.join(', ')}</div>
          <div className="links">
            <a className="chip-link" href={paper.links.arxiv} target="_blank" rel="noreferrer">arXiv ↗</a>
            <a className="chip-link" href={paper.links.pdf} target="_blank" rel="noreferrer">PDF ↗</a>
            <a className="chip-link" href={paper.links.hf} target="_blank" rel="noreferrer">Hugging Face ↗</a>
            {paper.links.github && (
              <a className="chip-link" href={paper.links.github} target="_blank" rel="noreferrer">GitHub ↗</a>
            )}
          </div>
          <TagLinks tags={paper.tags} />
        </header>

        <section id="problem" className="section">
          <h3><span className="num">01</span>Vấn đề</h3>
          <Prose src={paper.main_problem} />
        </section>

        <section id="idea" className="section">
          <h3><span className="num">02</span>Ý tưởng chính</h3>
          <Prose src={paper.main_idea} />
          {anim ? (
            <figure className="figure">
              <div className="figure-frame">
                <AnimationFrame key={replay} src={anim.src} title={`Animation minh hoạ: ${paper.title}`} />
                <div className="figure-bar">
                  <span>Animation do agent tạo · chạy trong sandbox</span>
                  <button onClick={() => setReplay((n) => n + 1)}>↻ Chạy lại</button>
                </div>
              </div>
              <figcaption className="figcaption">
                <span className="lab">Diễn giải</span>
                <span dangerouslySetInnerHTML={{ __html: md(anim.caption).replace(/^<p>|<\/p>\s*$/g, '') }} />
              </figcaption>
            </figure>
          ) : (
            <div className="figure-empty">
              Bài từ hệ thống cũ nên chưa có animation.
              <br />
              <span style={{ fontSize: 13 }}>Ở v2, mọi bài đều bắt buộc có animation và phần diễn giải ngay bên dưới.</span>
            </div>
          )}
          {paper.analogy && (
            <blockquote className="analogy">
              <span className="lab">Ví dụ đời thường</span>
              {paper.analogy}
            </blockquote>
          )}
        </section>

        <section id="results" className="section">
          <h3><span className="num">03</span>Kết quả</h3>
          <Prose src={paper.main_results} />
        </section>

        <section id="conclusion" className="section">
          <h3><span className="num">04</span>Kết luận & hướng tiếp</h3>
          <Prose src={paper.conclusion} />
        </section>
      </article>
      <aside className="paper-side">
        <div className="rail-card">
          <h4>Liên kết <span className="muted">{links.length}</span></h4>
          <ul className="link-list">
            {links.map((l) => (
              <li key={l.label}>
                <a href={l.href} target="_blank" rel="noreferrer" title={l.href}>
                  <span className="li-ico" style={{ '--h': `var(--c${l.c})` } as CSSProperties}>{l.ico}</span>
                  <span className="li-txt">
                    <b>{l.label}</b>
                    <small>{l.href.replace(/^https?:\/\/(www\.)?/, '')}</small>
                  </span>
                  <span className="li-go">↗</span>
                </a>
              </li>
            ))}
          </ul>
        </div>
        <div className="rail-card">
          <h4>Thông tin</h4>
          <dl className="facts">
            <dt>Xuất bản</dt><dd>{shortDate(paper.published)}</dd>
            <dt>Biên mục</dt><dd>{shortDate(paper.date)}</dd>
            <dt>Tác giả</dt><dd>{paper.authors.length}{paper.authors.length >= 5 ? '+' : ''} người</dd>
            <dt>Chủ đề</dt><dd>{paper.tags.length}</dd>
            <dt>Upvote</dt><dd className="upvote">▲ {paper.upvotes}</dd>
          </dl>
        </div>
        {related.length > 0 && (
          <div className="rail-card">
            <h4>Cùng chủ đề <span className="muted">{related.length} bài</span></h4>
            <ul className="related">
              {related.map((p) => (
                <li key={p.id}>
                  <Link to={`/paper/${p.id}`}>{p.title}</Link>
                  <div className="muted">{shortDate(p.date)} · ▲ {p.upvotes}</div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </aside>
    </div>
  );
}
