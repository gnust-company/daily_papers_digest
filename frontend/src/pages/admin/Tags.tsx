import { useMemo, useState } from 'react';
import { api, errText, type AdminTag, type TagRequest } from '../../api';
import { useToast } from '../../components/Bits';
import { fold } from '../../data';
import { usePoll } from './AdminLayout';

function RequestCard({ r, tags, onDone }: { r: TagRequest; tags: AdminTag[]; onDone: (m: string) => void }) {
  const [mode, setMode] = useState<'merge' | 'reject' | null>(null);
  const [target, setTarget] = useState('');
  const [reason, setReason] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const similar = useMemo(() => {
    const k = fold(r.name).replace(/[^a-z0-9]/g, '').slice(0, 5);
    return tags.filter((t) => t.name !== r.name && fold(t.name).replace(/[^a-z0-9]/g, '').includes(k)).slice(0, 5);
  }, [r.name, tags]);
  const decide = async (action: string) => {
    try {
      await api.post(`/api/admin/tag-requests/${r.id}/decide`, { action, reason, target: target || null });
      onDone(action === 'approve' ? 'Đã duyệt' : action === 'merge' ? `Đã gộp vào “${target}”` : 'Đã từ chối');
    } catch (e) {
      setErr(errText(e));
    }
  };
  return (
    <div className="req">
      <div className="kicker">
        #{r.id} · {r.kind === 'new' ? 'Tag mới' : 'Đổi tên'} · {r.requested_by}
        {r.paper_id && ` · bài ${r.paper_id}`}
      </div>
      <div className="req-title">
        {r.kind === 'rename' && (
          <>
            {r.tag_name}
            <span className="arrow">→</span>
          </>
        )}
        {r.name}
      </div>
      <blockquote>
        <span className="who">Lý do</span>
        {r.reason}
      </blockquote>
      {similar.length > 0 && (
        <div className="similar">
          Tag gần giống:
          {similar.map((t) => (
            <button key={t.name} className="pill" onClick={() => { setMode('merge'); setTarget(t.name); }}>
              {t.name} <span className="mono muted">{t.count}</span>
            </button>
          ))}
        </div>
      )}
      {mode === 'merge' && (
        <div className="field">
          <label>Gộp vào tag</label>
          <input className="input" list="all-tags" value={target} onChange={(e) => setTarget(e.target.value)} />
        </div>
      )}
      {mode && (
        <div className="field">
          <label>Lý do {mode === 'reject' ? '(bắt buộc)' : '(tuỳ chọn)'}</label>
          <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} />
        </div>
      )}
      {err && <p className="form-err">{err}</p>}
      <div className="btn-row">
        {!mode && <button className="btn primary" onClick={() => decide('approve')}>Duyệt</button>}
        {r.kind === 'new' && mode !== 'reject' && (
          <button className={`btn ${mode === 'merge' ? 'primary' : ''}`} onClick={() => (mode === 'merge' ? decide('merge') : setMode('merge'))} disabled={mode === 'merge' && !target}>
            Gộp vào tag có sẵn
          </button>
        )}
        {mode !== 'merge' && (
          <button className="btn danger" onClick={() => (mode === 'reject' ? decide('reject') : setMode('reject'))} disabled={mode === 'reject' && reason.trim().length < 10}>
            Từ chối
          </button>
        )}
        {mode && <button className="btn ghost" onClick={() => setMode(null)}>Huỷ</button>}
      </div>
    </div>
  );
}

function RenameForm({ tags, onDone }: { tags: AdminTag[]; onDone: (m: string) => void }) {
  const [current, setCurrent] = useState('');
  const [name, setName] = useState('');
  const [reason, setReason] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const send = async () => {
    try {
      await api.post('/api/admin/tags/rename', { current, new_name: name, reason });
      setCurrent('');
      setName('');
      setReason('');
      onDone('Đã tạo đề nghị đổi tên');
    } catch (e) {
      setErr(errText(e));
    }
  };
  return (
    <div className="card card-body" style={{ marginBottom: 20 }}>
      <h3 style={{ margin: '0 0 12px', fontSize: 15 }}>Đề nghị đổi tên</h3>
      <div className="two-col">
        <div className="field">
          <label>Tag hiện tại</label>
          <input className="input" list="all-tags" value={current} onChange={(e) => setCurrent(e.target.value)} />
        </div>
        <div className="field">
          <label>Tên mới</label>
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} />
        </div>
      </div>
      <div className="field">
        <label>Lý do (≥ 10 ký tự)</label>
        <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} />
        <span className="hint">Tên cũ sẽ thành alias, tìm theo tên cũ vẫn ra.</span>
      </div>
      {err && <p className="form-err">{err}</p>}
      <button className="btn" disabled={!current || !name || reason.trim().length < 10} onClick={send}>Gửi đề nghị</button>
    </div>
  );
}

export default function TagsAdmin() {
  const [reqs, reloadReqs, error] = usePoll(() => api.get<TagRequest[]>('/api/admin/tag-requests'), 15000);
  const [tags, reloadTags] = usePoll(() => api.get<AdminTag[]>('/api/admin/tags'), 0);
  const [q, setQ] = useState('');
  const [toast, show] = useToast();
  const done = (m: string) => {
    show(m);
    reloadReqs();
    reloadTags();
  };
  const shown = useMemo(() => {
    const k = fold(q);
    return (tags ?? []).filter((t) => !k || fold(t.name).includes(k) || t.aliases.some((a) => fold(a).includes(k))).slice(0, 200);
  }, [tags, q]);

  return (
    <>
      <h1>Biên mục chủ đề</h1>
      <p className="lede">Agent tìm tag có sẵn trước; tag mới được gắn ngay ở trạng thái chờ duyệt. Mọi đề xuất và đổi tên đều kèm lý do.</p>
      <datalist id="all-tags">{(tags ?? []).slice(0, 2000).map((t) => <option key={t.name} value={t.name} />)}</datalist>
      <h3 className="sub">Chờ duyệt {reqs && `(${reqs.length})`}</h3>
      {!reqs ? <div className="loading">{error ?? 'Đang tải…'}</div> : reqs.length === 0 ? <p className="muted">Không có đề xuất nào.</p> : reqs.map((r) => <RequestCard key={r.id} r={r} tags={tags ?? []} onDone={done} />)}
      <RenameForm tags={tags ?? []} onDone={done} />
      <div className="card">
        <div className="card-head">
          <h3>Tất cả tag {tags && `(${tags.length})`}</h3>
          <input className="input" style={{ maxWidth: 260 }} placeholder="Lọc…" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>Tag</th>
              <th>Số bài</th>
              <th>Alias</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((t) => (
              <tr key={t.name}>
                <td>
                  {t.name} {t.status === 'pending' && <span className="status warn">chờ duyệt</span>}
                </td>
                <td className="mono">{t.count}</td>
                <td className="muted" style={{ fontSize: 13 }}>{t.aliases.join(', ') || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {toast}
    </>
  );
}
