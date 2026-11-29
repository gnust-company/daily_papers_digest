import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, duration, errText, type JobEvent, type JobRow } from '../../api';
import { useToast } from '../../components/Bits';
import { shortDate } from '../../data';
import { usePoll } from './AdminLayout';
import { JOB_LABEL } from './runData';

const TABS: [string, string][] = [
  ['', 'Tất cả'],
  ['running', 'Đang chạy'],
  ['queued', 'Chờ'],
  ['done', 'Xong'],
  ['rejected', 'Bị từ chối'],
  ['failed', 'Lỗi'],
];

function JobDrawer({ job, onClose, onChanged }: { job: JobRow; onClose: () => void; onChanged: (m: string) => void }) {
  const [events, setEvents] = useState<JobEvent[]>([]);
  const last = useRef(0);
  const box = useRef<HTMLPreElement>(null);
  useEffect(() => {
    last.current = 0;
    setEvents([]);
    let alive = true;
    const load = () =>
      api.get<JobEvent[]>(`/api/admin/jobs/${job.id}/events?after=${last.current}`).then((ev) => {
        if (!alive || !ev.length) return;
        last.current = ev[ev.length - 1].id;
        setEvents((old) => [...old, ...ev]);
      });
    load();
    const t = job.status === 'running' || job.status === 'queued' ? setInterval(load, 2500) : undefined;
    return () => {
      alive = false;
      if (t) clearInterval(t);
    };
  }, [job.id, job.status]);
  useEffect(() => {
    box.current?.scrollTo({ top: box.current.scrollHeight });
  }, [events.length]);

  const act = async (what: 'retry' | 'cancel') => {
    try {
      await api.post(`/api/admin/jobs/${job.id}/${what}`);
      onChanged(what === 'retry' ? 'Đã xếp lại job' : 'Đã huỷ job');
    } catch (e) {
      onChanged(errText(e));
    }
  };

  return (
    <div className="drawer-wrap" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Chi tiết job">
        <div className="kicker">
          Job #{job.id} · {job.paper_id} · lần {job.attempt}
        </div>
        <h2>{job.title}</h2>
        <dl className="kv">
          <dt>Trạng thái</dt>
          <dd>
            <span className={`status ${JOB_LABEL[job.status][1]}`}>{JOB_LABEL[job.status][0]}</span>
          </dd>
          <dt>Runner</dt>
          <dd>{job.runner ? `${job.runner}${job.model ? ` · ${job.model}` : ''}` : '—'}</dd>
          <dt>Worker</dt>
          <dd>{job.worker ?? '—'}</dd>
          <dt>Thời gian</dt>
          <dd>{duration(job.started_at, job.finished_at)}</dd>
        </dl>
        {job.error && <pre className="log" style={{ marginBottom: 14 }}><span className="err">{job.error}</span></pre>}
        <div className="btn-row" style={{ marginBottom: 14 }}>
          {job.status === 'done' && <Link className="btn" to={`/paper/${job.paper_id}`}>Xem bài</Link>}
          {(job.status === 'failed' || job.status === 'rejected' || job.status === 'cancelled') && (
            <button className="btn primary" onClick={() => act('retry')}>Chạy lại bài này</button>
          )}
          {(job.status === 'running' || job.status === 'queued') && (
            <button className="btn danger" onClick={() => act('cancel')}>Huỷ</button>
          )}
        </div>
        <div className="kicker" style={{ marginBottom: 6 }}>Log</div>
        <pre className="log" ref={box} style={{ maxHeight: '52vh' }}>
          {events.length === 0 && <span className="muted">Chưa có log.</span>}
          {events.map((e) => (
            <div key={e.id} className={e.kind}>
              <span className="muted">{e.ts ? new Date(e.ts).toLocaleTimeString('vi-VN') : ''} </span>
              {e.kind === 'tool' ? '› ' : ''}
              {e.text}
            </div>
          ))}
        </pre>
      </div>
    </div>
  );
}

export default function Jobs() {
  const [tab, setTab] = useState('');
  const [jobs, reload, error] = usePoll(() => api.get<JobRow[]>(`/api/admin/jobs${tab ? `?status=${tab}` : ''}`), 4000, [tab]);
  const [openId, setOpenId] = useState<number | null>(null);
  const [toast, show] = useToast();
  const open = jobs?.find((j) => j.id === openId) ?? null;

  return (
    <>
      <h1>Hàng đợi</h1>
      <p className="lede">Mỗi bài là một job. Worker nhận job, chạy CLI trong thư mục riêng và gửi log về đây theo thời gian thực.</p>
      <div className="tabs">
        {TABS.map(([v, label]) => (
          <button key={v} className={tab === v ? 'on' : ''} onClick={() => setTab(v)}>
            {label}
          </button>
        ))}
      </div>
      {!jobs ? (
        <div className="loading">{error ?? 'Đang tải…'}</div>
      ) : (
        <div className="card">
          <table className="table">
            <thead>
              <tr>
                <th>#</th>
                <th>Bài</th>
                <th>Trạng thái</th>
                <th>Runner · worker</th>
                <th>Thời gian</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.id} className="clickable" onClick={() => setOpenId(j.id)}>
                  <td className="muted mono">{j.id}</td>
                  <td>
                    <div className="t">{j.title}</div>
                    <div className="muted" style={{ fontSize: 13 }}>
                      Ngày {shortDate(j.date)} · {j.paper_id}
                      {j.attempt > 1 && ` · lần ${j.attempt}`}
                    </div>
                  </td>
                  <td>
                    <span className={`status ${JOB_LABEL[j.status][1]}`}>
                      {j.status === 'running' && <i className="pulse" />}
                      {JOB_LABEL[j.status][0]}
                    </span>
                  </td>
                  <td className="muted">{j.runner ? `${j.runner} · ${j.worker ?? '—'}` : '—'}</td>
                  <td className="muted mono">{duration(j.started_at, j.finished_at)}</td>
                </tr>
              ))}
              {jobs.length === 0 && (
                <tr>
                  <td colSpan={5} className="muted">Không có job nào.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {open && <JobDrawer job={open} onClose={() => setOpenId(null)} onChanged={(m) => { show(m); reload(); }} />}
      {toast}
    </>
  );
}
