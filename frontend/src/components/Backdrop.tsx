import { memo, type ReactNode } from 'react';

/*
 * Fixed decorative layer behind the app, themed as a lab notebook:
 * engineering graph paper, plus a repeating tile of hand-drawn research
 * doodles (books, flask, atom, papers, a tiny network, loss curve, attention
 * map) and margin formulas. Colours come from CSS tokens so it follows the
 * light/dark theme. Purely presentational.
 */

const TILE_W = 980;
const TILE_H = 760;

// Each icon is drawn in a ~64px box centred on (0, 0).
const ICONS: Record<string, ReactNode> = {
  book: (
    <>
      <path d="M-30 -18 Q-15 -25 0 -16 Q15 -25 30 -18 V20 Q15 13 0 22 Q-15 13 -30 20 Z M0 -16 V22" />
      <path d="M-24 -9 Q-14 -14 -6 -8 M-24 -1 Q-14 -6 -6 0 M-24 7 Q-14 2 -6 8 M6 -8 Q14 -14 24 -9 M6 0 Q14 -6 24 -1" />
    </>
  ),
  flask: (
    <>
      <path d="M-9 -28 H9 M-5 -28 V-8 L-22 21 Q-25 28 -17 28 H17 Q25 28 22 21 L5 -8 V-28" />
      <path d="M-15 12 Q0 8 15 12" />
      <circle cx="-4" cy="19" r="2.5" />
      <circle cx="6" cy="21" r="1.8" />
      <circle cx="1" cy="2" r="1.6" />
      <circle cx="4" cy="-14" r="1.2" />
    </>
  ),
  atom: (
    <>
      <ellipse rx="31" ry="11" />
      <ellipse rx="31" ry="11" transform="rotate(60)" />
      <ellipse rx="31" ry="11" transform="rotate(-60)" />
      <circle r="3.5" className="fill" />
    </>
  ),
  paper: (
    <>
      <path d="M-20 -28 H10 L22 -16 V28 H-20 Z M10 -28 V-16 H22" />
      <path d="M-13 -16 H3 M-13 -8 H15 M-13 0 H15 M-13 8 H15 M-13 16 H6" />
    </>
  ),
  news: (
    <>
      <rect x="-32" y="-23" width="64" height="46" rx="2" />
      <path d="M-26 -15 H26 M-26 -6 H-2 M-26 1 H-2 M-26 8 H-2 M-26 15 H-8" />
      <rect x="4" y="-6" width="22" height="21" />
      <path d="M4 15 L12 6 L18 11 L26 2" />
    </>
  ),
  lens: (
    <>
      <circle cx="-6" cy="-6" r="17" />
      <path d="M-14 -12 Q-10 -18 -3 -19" />
      <path d="M7 7 L24 24" className="thick" />
    </>
  ),
  net: (() => {
    const L = [
      [-28, [-16, 0, 16]],
      [0, [-24, -8, 8, 24]],
      [28, [-8, 8]],
    ] as [number, number[]][];
    const lines: ReactNode[] = [];
    for (let i = 0; i < L.length - 1; i++)
      for (const a of L[i][1])
        for (const b of L[i + 1][1]) lines.push(<path key={`${i}${a}${b}`} d={`M${L[i][0]} ${a} L${L[i + 1][0]} ${b}`} className="thin" />);
    return (
      <>
        {lines}
        {L.flatMap(([x, ys]) => ys.map((y) => <circle key={`${x}${y}`} cx={x} cy={y} r="4.5" className="bg" />))}
      </>
    );
  })(),
  curve: (
    <>
      <path d="M-28 -28 V26 H32" />
      <path d="M-24 -22 C-16 8 -6 14 28 18" />
      <path d="M-24 -10 C-14 12 0 4 28 10" className="dash" />
      <path d="M-28 -16 h4 M-28 -4 h4 M-28 8 h4 M-12 26 v-4 M4 26 v-4 M20 26 v-4" />
    </>
  ),
  heat: (
    <>
      {Array.from({ length: 25 }, (_, k) => {
        const i = k % 5;
        const j = Math.floor(k / 5);
        const v = i === j ? 0.9 : Math.max(0.08, 0.6 - Math.abs(i - j) * 0.2 + ((i * 7 + j * 3) % 5) * 0.04);
        return <rect key={k} x={-25 + i * 10} y={-25 + j * 10} width="9" height="9" rx="1" className="fill" style={{ fillOpacity: v }} />;
      })}
    </>
  ),
  books: (
    <>
      <rect x="-28" y="10" width="54" height="12" rx="2" />
      <rect x="-22" y="-2" width="48" height="12" rx="2" />
      <rect x="-30" y="-14" width="50" height="12" rx="2" />
      <path d="M-20 10 V22 M-14 -2 V10 M10 -14 V-2" />
      <path d="M-10 -14 L-4 -30 L4 -27 L-1 -14" />
    </>
  ),
  tubes: (
    <>
      <path d="M-30 4 H30 M-30 12 H30 M-26 12 V26 M26 12 V26" />
      {[-18, 0, 18].map((x, i) => (
        <g key={x}>
          <path d={`M${x - 5} -26 V14 Q${x - 5} 20 ${x} 20 Q${x + 5} 20 ${x + 5} 14 V-26`} />
          <path d={`M${x - 5} ${[-2, 6, -10][i]} H${x + 5}`} className="thin" />
        </g>
      ))}
    </>
  ),
  dna: (() => {
    let a = '';
    let b = '';
    const rungs: ReactNode[] = [];
    for (let k = 0; k <= 24; k++) {
      const y = -30 + k * 2.5;
      const x = Math.sin(k / 3.8) * 12;
      a += `${k ? 'L' : 'M'}${x.toFixed(1)} ${y}`;
      b += `${k ? 'L' : 'M'}${(-x).toFixed(1)} ${y}`;
      if (k % 3 === 1) rungs.push(<path key={k} d={`M${x.toFixed(1)} ${y} L${(-x).toFixed(1)} ${y}`} className="thin" />);
    }
    return (
      <>
        <path d={a} />
        <path d={b} />
        {rungs}
      </>
    );
  })(),
};

type Item = { x: number; y: number; r?: number; c: number; s?: number } & ({ icon: string } | { text: string; mono?: boolean });

const ITEMS: Item[] = [
  { x: 80, y: 80, r: -12, c: 1, icon: 'book' },
  { x: 330, y: 70, c: 5, text: 'softmax(QKᵀ/√d)·V' },
  { x: 590, y: 100, r: 14, c: 2, icon: 'flask' },
  { x: 840, y: 78, r: -6, c: 4, text: '∇θ ℒ(θ)' },
  { x: 190, y: 250, r: 8, c: 5, icon: 'net' },
  { x: 440, y: 240, r: -5, c: 3, text: 'p(x | z)' },
  { x: 680, y: 260, c: 4, icon: 'atom' },
  { x: 900, y: 250, r: 10, c: 1, icon: 'paper' },
  { x: 70, y: 420, r: -4, c: 2, text: 'KL(q ‖ p)' },
  { x: 310, y: 420, r: -10, c: 1, icon: 'heat' },
  { x: 540, y: 430, r: 4, c: 5, text: 'arXiv:2611.∗', mono: true },
  { x: 790, y: 420, r: -14, c: 3, icon: 'lens' },
  { x: 140, y: 600, r: 10, c: 4, icon: 'curve' },
  { x: 400, y: 590, r: -4, c: 2, icon: 'news' },
  { x: 640, y: 610, c: 1, text: 'σ(Wx + b)' },
  { x: 880, y: 600, r: 8, c: 5, icon: 'books' },
  { x: 40, y: 175, r: -8, c: 3, text: '§2.1', s: 0.8 },
  { x: 760, y: 340, r: 6, c: 2, text: 'Fig. 3', s: 0.85 },
  { x: 250, y: 505, c: 3, text: '[12]', mono: true, s: 0.8 },
  { x: 500, y: 690, r: -3, c: 4, text: '∑ᵢ αᵢ vᵢ' },
  { x: 470, y: 160, r: 12, c: 2, icon: 'dna', s: 0.9 },
  { x: 720, y: 520, r: -8, c: 3, icon: 'tubes', s: 0.9 },
  { x: 950, y: 440, r: 90, c: 4, text: 'E[log p(x)]', s: 0.85 },
  { x: 200, y: 700, r: -6, c: 1, text: 'argmin', s: 0.85 },
];

function Backdrop() {
  return (
    <div className="backdrop" aria-hidden="true">
      <div className="bd-wash" />
      <div className="bd-grid" />
      <svg className="bd-motif" width="100%" height="100%">
        <defs>
          <pattern id="bd-doodles" width={TILE_W} height={TILE_H} patternUnits="userSpaceOnUse">
            {ITEMS.map((it, i) => (
              <g key={i} className={`c${it.c}`} transform={`translate(${it.x} ${it.y}) rotate(${it.r ?? 0}) scale(${it.s ?? 1})`}>
                {'icon' in it ? ICONS[it.icon] : <text className={it.mono ? 'mono' : undefined} textAnchor="middle" dominantBaseline="middle">{it.text}</text>}
              </g>
            ))}
          </pattern>
        </defs>
        <rect width="100%" height="100%" fill="url(#bd-doodles)" />
      </svg>
      <div className="bd-grain" />
    </div>
  );
}

export default memo(Backdrop);
