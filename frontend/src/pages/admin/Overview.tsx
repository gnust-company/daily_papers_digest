import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ago, api, duration, errText, type Overview as OverviewData } from '../../api';
import { useToast } from '../../components/Bits';
import { isoDate, longDate, shortDate } from '../../data';
import { usePoll } from './AdminLayout';
import { ENTRY_LABEL, RUN_LABEL, TRIGGER_LABEL } from './runData';

function Backfill({ missing, onDone }: { missing: string[]; onDone: (msg: string) => void }) {
  const yesterday = isoDate(new Date(Date.now() - 864e5));
  const [start, setStart] = useState(missing[0] ?? yesterday);
  const [end, setEnd] = useState(missing[missing.length - 1] ?? yesterday);
  const [picked, setPicked] = useState<Set<string>>(new Set(missing));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const send = async (body: object) => {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<{ queued: string[] }>('/api/admin/runs', body);
      onDone(`Đã xếp lịch chạy lại ${r.queued.length} ngày`);
    } catch (e) {
      setErr(errText(e));
    } finally {
      setBusy(false);
    }
  };
  const toggle = (d: string) => {
    const n = new Set(picked);
    n.has(d) ? n.delete(d) : n.add(d);
    setPicked(n);
  };

  return (
    <div className="card" style={{ marginBottom: 20 }}>
      <div className="card-head">
        <h3>Chạy lại ngày</h3>
        <span className="muted" style={{ fontSize: 13 }}>Dùng khi hệ thống bị tắt vài ngày. Bài đã biên mục giữ nguyên, chỉ cập nhật upvote.</span>
      </div>
      <div className="card-body">
        {missing.length > 0 ? (
          <>
            <p className="sec" style={{ margin: '0 0 10px', fontSize: 14 }}>
              {missing.length} ngày trong 30 ngày qua chưa có lượt chạy thành công:
            </p>
            <div className="day-chips">
              {missing.map((d) => (
                <button key={d} className={`pill ${picked.has(d) ? 'on' : ''}`} onClick={() => toggle(d)} title={longDate(d)}>
                  {shortDate(d)}
                </button>
              ))}
            </div>
            <div className="btn-row" style={{ marginTop: 12 }}>
              <button className="btn primary" disabled={busy || picked.size === 0} onClick={() => send({ dates: [...picked].sort() })}>
                Chạy {picked.size} ngày đã chọn
              </button>
            </div>
            <div className="hr" style={{ margin: '16px 0' }} />
          </>
        ) : (
          <p className="sec" style={{ margin: '0 0 12px', fontSize: 14 }}>Không thiếu ngày nào trong 30 ngày qua.</p>
        )}
        <div className="range-form">
          <div className="field">
            <label>Từ ngày</label>
            <input className="input" type="date" value={start} max={yesterday} onChange={(e) => setStart(e.target.value)} />
          </div>
          <div className="field">
            <label>Đến ngày</label>
            <input className="input" type="date" value={end} max={yesterday} onChange={(e) => setEnd(e.target.value)} />
          </div>
          <button className="btn" disabled={busy || !start} onClick={() => send({ start, end: end || start })}>
            Chạy lại khoảng này
          </button>
        </div>
        {err && <p className="form-err">{err}</p>}
      </div>
    </div>
  );
}

export default function Overview() {
  const [day, setDay] = useState<string | null>(null);
  const [data, reload, error] = usePoll(() => api.get<OverviewData>(`/api/admin/overview${day ? `?day=${day}` : ''}`), 5000, [day]);
  const [toast, show] = useToast();

  if (!data) return <div className="loading">{error ?? 'Đang tải…'}</div>;
  const board = data.board;
  const counts = board ? board.entries.reduce<Record<string, number>>((m, e) => ((m[e.status] = (m[e.status] ?? 0) + 1), m), {}) : {};
  const online = data.workers.filter((w) => !w.revoked && w.last_seen && Date.now() - new Date(w.last_seen).getTime() < 90_000);

  return (
    <>
      <h1>Tổng quan</h1>
      <p className="lede">
        Lượt kế tiếp: <b>{data.next_run ? new Date(data.next_run).toLocaleString('vi-VN') : 'chưa lên lịch'}</b> · {online.length}/
        {data.workers.filter((w) => !w.revoked).length} worker trực tuyến.{' '}
        {online.length === 0 && <Link to="/admin/workers">Thêm hoặc bật worker →</Link>}
      </p>

      <div className="grid-4">
        <div className="stat">
          <div className="k">Đã biên mục</div>
          <div className="v">{counts.accepted ?? 0}</div>
          <div className="s">{board ? longDate(board.date) : '—'}</div>
        </div>
        <div className="stat">
          <div className="k">Đang xử lý</div>
          <div className="v">{counts.queued ?? 0}</div>
          <div className="s">{counts.candidate ?? 0} ứng viên chờ lượt</div>
        </div>
        <div className="stat">
          <div className="k">Bị loại</div>
          <div className="v">{counts.rejected ?? 0}</div>
          <div className="s">{counts.failed ?? 0} lỗi · {counts.repeat ?? 0} lặp lại</div>
        </div>
        <div className="stat">
          <div className="k">Ngày còn thiếu</div>
          <div className="v">{data.missing_30.length}</div>
          <div className="s">trong 30 ngày qua</div>
        </div>
      </div>

      <Backfill key={data.missing_30.join()} missing={data.missing_30} onDone={(m) => { show(m); setTimeout(reload, 1500); }} />

      {board && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div className="card-head">
            <h3>Ngày {shortDate(board.date)}</h3>
            {board.run && (
              <span className={`status ${RUN_LABEL[board.run.status][1]}`}>
                {board.run.status === 'running' && <i className="pulse" />}
                {RUN_LABEL[board.run.status][0]} · {TRIGGER_LABEL[board.run.trigger]}
              </span>
            )}
          </div>
          {board.run?.error && <div className="card-body form-err">{board.run.error}</div>}
          <table className="table">
            <thead>
              <tr>
                <th>Hạng</th>
                <th>Bài</th>
                <th>Trạng thái</th>
                <th>Runner</th>
                <th>Thời gian</th>
              </tr>
            </thead>
            <tbody>
              {board.entries.map((e) => (
                <tr key={e.paper_id}>
                  <td className="muted mono">#{e.rank}</td>
                  <td>
                    <div className="t">{e.status === 'accepted' ? <Link to={`/paper/${e.paper_id}`}>{e.title}</Link> : e.title}</div>
                    <div className="muted" style={{ fontSize: 13 }}>
                      {e.paper_id} · ▲ {e.upvotes}
                      {e.reason && <> · {e.reason}</>}
                    </div>
                  </td>
                  <td>
                    <span className={`status ${ENTRY_LABEL[e.status][1]}`}>
                      {e.status === 'queued' && e.job?.status === 'running' && <i className="pulse" />}
                      {ENTRY_LABEL[e.status][0]}
                    </span>
                  </td>
                  <td className="muted">{e.job ? `${e.job.runner ?? '—'}${e.job.worker ? ` · ${e.job.worker}` : ''}${e.job.attempt > 1 ? ` · lần ${e.job.attempt}` : ''}` : e.decided_by || '—'}</td>
                  <td className="muted mono">{e.job ? duration(e.job.started_at, e.job.finished_at) : '—'}</td>
                </tr>
              ))}
              {board.entries.length === 0 && (
                <tr>
                  <td colSpan={5} className="muted">Không có bài nào đủ upvote trong ngày này.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      <div className="card">
        <div className="card-head">
          <h3>Các lượt chạy</h3>
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>Ngày</th>
              <th>Kiểu</th>
              <th>Trạng thái</th>
              <th>Lấy về</th>
              <th>Biên mục / loại</th>
              <th>Bắt đầu</th>
            </tr>
          </thead>
          <tbody>
            {data.runs.map((r) => (
              <tr key={r.id} className="clickable" onClick={() => setDay(r.date)}>
                <td>{shortDate(r.date)}</td>
                <td className="muted">{TRIGGER_LABEL[r.trigger]}</td>
                <td>
                  <span className={`status ${RUN_LABEL[r.status][1]}`}>{RUN_LABEL[r.status][0]}</span>
                </td>
                <td className="mono">{r.fetched}</td>
                <td className="mono">
                  {r.accepted} / {r.rejected}
                </td>
                <td className="muted">{ago(r.started_at)}</td>
              </tr>
            ))}
            {data.runs.length === 0 && (
              <tr>
                <td colSpan={6} className="muted">Chưa có lượt chạy nào. Chọn ngày ở trên để chạy thử.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {toast}
    </>
  );
}
