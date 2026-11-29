import { lazy, Suspense, useEffect, useState } from 'react';
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import Today from './pages/Today';
import PaperPage from './pages/Paper';
import Explore from './pages/Explore';
import Search from './pages/Search';
import Backdrop from './components/Backdrop';
import { MOCK } from './data';

/**
 * VITE_ADMIN=false (the public GitHub Pages build) drops the admin section entirely: no nav entry,
 * no route, and since the condition is a build-time constant the admin chunk is not even emitted.
 * The admin UI is served only by the server, under a secret path (see frontend/Caddyfile).
 */
const ADMIN = import.meta.env.VITE_ADMIN !== 'false';
const AdminApp = ADMIN ? lazy(() => import('./pages/admin/AdminApp')) : null;

type ThemeMode = 'light' | 'dark' | 'system';

const SUN = (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
  </svg>
);
const MOON = (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />
  </svg>
);
const AUTO = (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
    <rect x="3" y="4" width="18" height="12" rx="2" />
    <path d="M8 20h8M12 16v4" />
  </svg>
);

/** Light / dark / follow-the-OS switch. "system" clears the stored choice. */
function ThemeToggle() {
  const [mode, setMode] = useState<ThemeMode>(
    (document.documentElement.dataset.theme as ThemeMode | undefined) ?? 'system',
  );
  const pick = (next: ThemeMode) => {
    const root = document.documentElement;
    try {
      if (next === 'system') {
        delete root.dataset.theme;
        localStorage.removeItem('theme');
      } else {
        root.dataset.theme = next;
        localStorage.setItem('theme', next);
      }
    } catch {
      /* storage unavailable */
    }
    setMode(next);
    window.dispatchEvent(new Event('themechange'));
  };
  const opts: [ThemeMode, string, JSX.Element][] = [
    ['light', 'Sáng', SUN],
    ['dark', 'Tối', MOON],
    ['system', 'Theo hệ thống', AUTO],
  ];
  return (
    <div className="theme-switch" role="radiogroup" aria-label="Giao diện">
      {opts.map(([m, label, icon]) => (
        <button key={m} role="radio" aria-checked={mode === m} aria-label={label} title={label} className={mode === m ? 'on' : ''} onClick={() => pick(m)}>
          {icon}
        </button>
      ))}
    </div>
  );
}

const NAV: [string, string, JSX.Element][] = [
  ['/', 'Hôm nay', <><rect x="4" y="5" width="16" height="15" rx="2" /><path d="M4 10h16M9 3v4M15 3v4" /></>],
  ['/explore', 'Khám phá', <><circle cx="12" cy="12" r="8.5" /><path d="m15.5 8.5-2 5-5 2 2-5z" /></>],
  ['/search', 'Tra cứu', <><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4-4" /></>],
  ...(ADMIN
    ? ([['/admin', 'Quản trị', <><path d="M4 7h10M18 7h2M4 17h4M12 17h8" /><circle cx="16" cy="7" r="2" /><circle cx="10" cy="17" r="2" /></>]] as [string, string, JSX.Element][])
    : []),
];

function Topbar() {
  const navigate = useNavigate();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.key === '/' || (e.key === 'k' && (e.metaKey || e.ctrlKey))) && !(e.target instanceof HTMLInputElement) && !(e.target instanceof HTMLTextAreaElement)) {
        e.preventDefault();
        navigate('/search');
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [navigate]);

  return (
    <header className="topbar">
      <div className="topbar-inner">
        <Link to="/" className="wordmark">
          Daily <em>Papers</em>
        </Link>
        <nav className="nav">
          {NAV.map(([to, label, icon]) => (
            <NavLink key={to} to={to} end={to === '/'}>
              <svg className="nav-ico" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                {icon}
              </svg>
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="topbar-right">
          {MOCK && <span className="mock-badge">mock · dữ liệu tĩnh</span>}
          <div className="quick-search" onClick={() => navigate('/search')}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
            Tìm bài, tác giả, chủ đề
            <kbd>/</kbd>
          </div>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

export default function App() {
  return (
    <>
      <ScrollToTop />
      <Backdrop />
      <Topbar />
      <main className="page">
        <Routes>
          <Route path="/" element={<Today />} />
          <Route path="/day/:date" element={<Today />} />
          <Route path="/paper/:id" element={<PaperPage />} />
          <Route path="/explore" element={<Explore />} />
          <Route path="/search" element={<Search />} />
          {AdminApp && (
            <Route
              path="/admin/*"
              element={
                <Suspense fallback={<div className="loading">Đang mở trang quản trị…</div>}>
                  <AdminApp />
                </Suspense>
              }
            />
          )}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </>
  );
}
