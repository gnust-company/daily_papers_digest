import { useCallback, useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { api, errText, type TagRequest, adminToken } from '../../api';

/** Re-runs `fn` every `ms` while mounted; returns [data, reload, error]. */
export function usePoll<T>(fn: () => Promise<T>, ms: number, deps: unknown[] = []): [T | null, () => void, string | null] {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback(() => {
    fn().then(
      (d) => {
        setData(d);
        setError(null);
      },
      (e) => setError(errText(e)),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    load();
    if (!ms) return;
    const t = setInterval(load, ms);
    return () => clearInterval(t);
  }, [load, ms]);
  return [data, load, error];
}

function Login({ onDone }: { onDone: () => void }) {
  const [pw, setPw] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await api.post<{ token: string }>('/api/admin/login', { password: pw });
      adminToken.set(r.token);
      onDone();
    } catch (x) {
      setErr(errText(x));
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className="login card" onSubmit={submit}>
      <div className="kicker">Quản trị</div>
      <h1>Đăng nhập</h1>
      <div className="field">
        <label htmlFor="pw">Mật khẩu admin</label>
        <input id="pw" className="input" type="password" autoFocus value={pw} onChange={(e) => setPw(e.target.value)} />
        <span className="hint">Đặt bằng ADMIN_PASSWORD lần chạy đầu, hoặc `dp-admin set-password`.</span>
      </div>
      {err && <p className="form-err">{err}</p>}
      <button className="btn primary" disabled={busy || !pw}>Đăng nhập</button>
    </form>
  );
}

export default function AdminLayout() {
  const [state, setState] = useState<'checking' | 'in' | 'out'>('checking');
  const [open, setOpen] = useState(0);
  const check = useCallback(() => {
    if (!adminToken.get()) return setState('out');
    api.get('/api/admin/me').then(
      () => setState('in'),
      () => setState('out'),
    );
  }, []);
  useEffect(() => {
    check();
    const out = () => setState('out');
    window.addEventListener('dp-unauthorized', out);
    return () => window.removeEventListener('dp-unauthorized', out);
  }, [check]);
  useEffect(() => {
    if (state !== 'in') return;
    const load = () => api.get<TagRequest[]>('/api/admin/tag-requests').then((r) => setOpen(r.length), () => {});
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, [state]);

  if (state === 'checking') return <div className="loading">Đang kiểm tra phiên đăng nhập…</div>;
  if (state === 'out') return <Login onDone={check} />;
  return (
    <div className="admin">
      <nav className="admin-nav">
        <div className="kicker">Quản trị</div>
        <NavLink to="/admin" end>Tổng quan</NavLink>
        <NavLink to="/admin/jobs">Hàng đợi</NavLink>
        <NavLink to="/admin/workers">Workers</NavLink>
        <NavLink to="/admin/tags">
          Biên mục chủ đề {open > 0 && <span className="count">{open}</span>}
        </NavLink>
        <NavLink to="/admin/settings">Cài đặt</NavLink>
        <button className="btn ghost" style={{ marginTop: 12, justifyContent: 'flex-start' }} onClick={() => { adminToken.set(null); setState('out'); }}>
          Đăng xuất
        </button>
      </nav>
      <div className="reveal">
        <Outlet />
      </div>
    </div>
  );
}
