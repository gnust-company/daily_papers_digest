import { useState } from 'react';
import { ago, api, errText, RUNNER_LABEL, type WorkerConfig, type WorkerRow } from '../../api';
import { useToast } from '../../components/Bits';
import { usePoll } from './AdminLayout';

const RUNNERS = ['kimi', 'claude'] as const;
const MODEL_HINT: Record<string, string> = {
  kimi: 'Để trống = model mặc định trong config của Kimi Code',
  claude: 'vd: sonnet, opus, hoặc id đầy đủ',
};
const LOGIN: Record<string, string> = {
  kimi: 'docker exec -it daily-papers-worker-1 kimi login',
  claude: 'docker exec -it daily-papers-worker-1 claude   # rồi gõ /login',
};

function isOnline(w: WorkerRow) {
  return !!w.last_seen && Date.now() - new Date(w.last_seen).getTime() < 90_000;
}

function ConfigDrawer({ w, onClose, onSaved }: { w: WorkerRow; onClose: () => void; onSaved: (m: string) => void }) {
  const [cfg, setCfg] = useState<WorkerConfig>(() => ({
    ...w.config,
    runners: Object.fromEntries(RUNNERS.map((r) => [r, w.config.runners[r] ?? { enabled: false, model: '', extra_args: [] }])),
  }));
  const [err, setErr] = useState<string | null>(null);
  const setRunner = (r: string, patch: Partial<WorkerConfig['runners'][string]>) =>
    setCfg({ ...cfg, runners: { ...cfg.runners, [r]: { ...cfg.runners[r], ...patch } } });
  const order = [...cfg.order.filter((r) => (RUNNERS as readonly string[]).includes(r)), ...RUNNERS.filter((r) => !cfg.order.includes(r))];
  const save = async () => {
    try {
      await api.put(`/api/admin/workers/${w.id}/config`, { ...cfg, order });
      onSaved('Đã lưu cấu hình, worker nhận ở heartbeat kế tiếp');
      onClose();
    } catch (e) {
      setErr(errText(e));
    }
  };
  return (
    <div className="drawer-wrap" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Cấu hình worker">
        <div className="kicker">Cấu hình worker</div>
        <h2>{w.name}</h2>
        <p className="sec" style={{ fontSize: 14, marginTop: 0 }}>
          Runner đầu tiên trong danh sách là runner chính; khi job lỗi, lần thử sau dùng runner kế tiếp.
        </p>
        {order.map((r, i) => {
          const rep = w.runners[r];
          const rc = cfg.runners[r];
          return (
            <div key={r} className="runner-cfg">
              <div className="runner-cfg-head">
                <label className="check">
                  <input type="checkbox" checked={rc.enabled} onChange={(e) => setRunner(r, { enabled: e.target.checked })} />
                  <b>{RUNNER_LABEL[r]}</b>
                </label>
                <span className="muted" style={{ fontSize: 12.5 }}>
                  {!rep ? 'chưa báo cáo' : !rep.installed ? 'chưa cài trên máy này' : rep.auth_ok === false ? 'chưa đăng nhập' : rep.version}
                </span>
                <span className="btn-row" style={{ marginLeft: 'auto' }}>
                  <button className="btn ghost" disabled={i === 0} onClick={() => setCfg({ ...cfg, order: [r, ...order.filter((x) => x !== r)] })}>
                    Đặt làm chính
                  </button>
                </span>
              </div>
              <div className="two-col">
                <div className="field">
                  <label>Model</label>
                  <input className="input mono" value={rc.model} placeholder={r === 'kimi' ? 'mặc định' : 'sonnet'} onChange={(e) => setRunner(r, { model: e.target.value })} />
                  <span className="hint">{MODEL_HINT[r]}</span>
                </div>
                <div className="field">
                  <label>Tham số thêm</label>
                  <input
                    className="input mono"
                    value={rc.extra_args.join(' ')}
                    onChange={(e) => setRunner(r, { extra_args: e.target.value.split(' ').filter(Boolean) })}
                  />
                  <span className="hint">Ghép sau tham số mặc định</span>
                </div>
              </div>
            </div>
          );
        })}
        <div className="two-col">
          <div className="field">
            <label>Số job song song</label>
            <input className="input" type="number" min={1} max={8} value={cfg.concurrency} onChange={(e) => setCfg({ ...cfg, concurrency: +e.target.value })} />
          </div>
          <div className="field">
            <label>Giới hạn mỗi job (phút)</label>
            <input className="input" type="number" min={5} max={120} value={cfg.timeout_min} onChange={(e) => setCfg({ ...cfg, timeout_min: +e.target.value })} />
          </div>
        </div>
        {err && <p className="form-err">{err}</p>}
        <div className="btn-row">
          <button className="btn primary" onClick={save}>Lưu cấu hình</button>
          <button className="btn ghost" onClick={onClose}>Huỷ</button>
        </div>
      </div>
    </div>
  );
}

function AddDrawer({ onClose, onCreated }: { onClose: () => void; onCreated: () => void }) {
  const [name, setName] = useState('');
  const [token, setToken] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const create = async () => {
    try {
      const r = await api.post<{ token: string }>('/api/admin/workers', { name });
      setToken(r.token);
      onCreated();
    } catch (e) {
      setErr(errText(e));
    }
  };
  return (
    <div className="drawer-wrap" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Thêm worker">
        <div className="kicker">Thêm worker</div>
        <h2>Kết nối một máy chạy agent</h2>
        {!token ? (
          <>
            <div className="field">
              <label>Tên worker</label>
              <input className="input" value={name} placeholder="vd: server, laptop" onChange={(e) => setName(e.target.value)} autoFocus />
            </div>
            {err && <p className="form-err">{err}</p>}
            <button className="btn primary" disabled={!name} onClick={create}>Tạo token</button>
          </>
        ) : (
          <>
            <p className="sec" style={{ fontSize: 14 }}>
              Token chỉ hiện <b>một lần</b>. Đặt vào <span className="mono">.env</span> của máy worker:
            </p>
            <pre className="code">DP_WORKER_TOKEN={token}</pre>
            <p className="sec" style={{ fontSize: 14 }}>
              <b>Cách A: trong docker compose của server.</b> Chạy rồi đăng nhập CLI một lần (lưu ở volume, không phải đăng nhập lại):
            </p>
            <pre className="code">{`docker compose up -d worker\n${LOGIN.kimi}`}</pre>
            <p className="sec" style={{ fontSize: 14 }}>
              <b>Cách B: chạy thẳng trên máy bạn</b>, dùng luôn đăng nhập sẵn có của Kimi Code / Claude Code:
            </p>
            <pre className="code">{`cd worker && uv venv && uv pip install -e '.[browser]'\nDP_SERVER=${location.origin} DP_WORKER_TOKEN=${token.slice(0, 8)}… .venv/bin/dp-worker start`}</pre>
            <button className="btn primary" onClick={onClose}>Xong</button>
          </>
        )}
      </div>
    </div>
  );
}

export default function Workers() {
  const [workers, reload, error] = usePoll(() => api.get<WorkerRow[]>('/api/admin/workers'), 10000);
  const [editing, setEditing] = useState<WorkerRow | null>(null);
  const [adding, setAdding] = useState(false);
  const [toast, show] = useToast();

  const revoke = async (w: WorkerRow) => {
    if (!confirm(`Thu hồi token của ${w.name}? Worker này sẽ ngừng nhận job.`)) return;
    await api.post(`/api/admin/workers/${w.id}/revoke`);
    show('Đã thu hồi');
    reload();
  };

  return (
    <>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 16 }}>
        <div>
          <h1>Workers</h1>
          <p className="lede">Mỗi worker chạy Kimi Code hoặc Claude Code. Trạng thái đăng nhập được kiểm tra mỗi 6 giờ và khi worker khởi động.</p>
        </div>
        <button className="btn primary" onClick={() => setAdding(true)}>+ Thêm worker</button>
      </div>
      {!workers ? (
        <div className="loading">{error ?? 'Đang tải…'}</div>
      ) : workers.length === 0 ? (
        <div className="card card-body">Chưa có worker nào. Bấm “Thêm worker” để lấy token.</div>
      ) : (
        <div className="workers">
          {workers.map((w) => (
            <div className={`worker ${w.revoked ? 'req done' : ''}`} key={w.id}>
              <h3>
                {w.name}
                <span className={`status ${w.revoked ? 'idle' : isOnline(w) ? 'ok' : 'warn'}`}>
                  {w.revoked ? 'Đã thu hồi' : isOnline(w) ? 'Trực tuyến' : 'Ngoại tuyến'}
                </span>
              </h3>
              <dl className="kv">
                <dt>Heartbeat</dt>
                <dd>{ago(w.last_seen)}</dd>
                <dt>Thứ tự</dt>
                <dd>{w.config.order.filter((r) => w.config.runners[r]?.enabled).map((r) => RUNNER_LABEL[r]).join(' → ') || '—'}</dd>
                <dt>Song song</dt>
                <dd>{w.config.concurrency} job · tối đa {w.config.timeout_min} phút</dd>
              </dl>
              <div className="runner-list">
                {RUNNERS.map((r) => {
                  const rep = w.runners[r];
                  const cls = !rep || !rep.installed ? 'idle' : rep.auth_ok === false ? 'bad' : rep.auth_ok ? 'ok' : 'warn';
                  return (
                    <div key={r} className="runner-row">
                      <span className={`status ${cls}`}>{RUNNER_LABEL[r]}</span>
                      <span className="muted" style={{ fontSize: 12.5 }}>
                        {!rep ? 'chưa báo cáo' : !rep.installed ? 'chưa cài' : `${rep.version} · ${rep.detail}`}
                      </span>
                      {rep?.installed && rep.auth_ok === false && <code className="login-cmd">{LOGIN[r]}</code>}
                    </div>
                  );
                })}
              </div>
              {!w.revoked && (
                <div className="btn-row" style={{ marginTop: 12 }}>
                  <button className="btn" onClick={() => setEditing(w)}>Cấu hình</button>
                  <button className="btn ghost danger" onClick={() => revoke(w)}>Thu hồi token</button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      {editing && <ConfigDrawer w={editing} onClose={() => setEditing(null)} onSaved={(m) => { show(m); reload(); }} />}
      {adding && <AddDrawer onClose={() => setAdding(false)} onCreated={reload} />}
      {toast}
    </>
  );
}
