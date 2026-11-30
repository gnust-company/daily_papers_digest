import { useEffect, useState } from 'react';
import { api, errText, type Settings as S } from '../../api';
import { useToast } from '../../components/Bits';

function Chips({ value, onChange, placeholder }: { value: string[]; onChange: (v: string[]) => void; placeholder: string }) {
  const [text, setText] = useState('');
  const add = () => {
    const t = text.trim();
    if (t && !value.includes(t)) onChange([...value, t]);
    setText('');
  };
  return (
    <div className="chips-edit">
      {value.map((v) => (
        <span key={v} className="pill">
          {v}
          <button aria-label={`Bỏ ${v}`} onClick={() => onChange(value.filter((x) => x !== v))}>×</button>
        </span>
      ))}
      <input value={text} placeholder={placeholder} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), add())} onBlur={add} />
    </div>
  );
}

export default function Settings() {
  const [s, setS] = useState<S | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [toast, show] = useToast();
  useEffect(() => {
    api.get<S>('/api/admin/settings').then(setS, (e) => setErr(errText(e)));
  }, []);
  if (!s) return <div className="loading">{err ?? 'Đang tải…'}</div>;
  const set = <K extends keyof S>(k: K, v: S[K]) => setS({ ...s, [k]: v });
  const num = (k: keyof S) => (e: React.ChangeEvent<HTMLInputElement>) => set(k, +e.target.value as never);

  const save = async () => {
    setErr(null);
    try {
      setS(await api.put<S>('/api/admin/settings', s));
      show('Đã lưu cài đặt');
    } catch (e) {
      setErr(errText(e));
    }
  };

  return (
    <>
      <h1>Cài đặt</h1>
      <p className="lede">Áp dụng cho các lượt chạy và job tạo sau khi lưu. Quy tắc cho agent được đưa vào AGENTS.md của từng job.</p>

      <div className="card card-body settings-block">
        <h3>Lịch chạy</h3>
        <div className="two-col">
          <div className="field">
            <label>Giờ chạy mỗi ngày</label>
            <input className="input" type="time" value={s.daily_time} onChange={(e) => set('daily_time', e.target.value)} />
            <span className="hint">Lượt chạy lúc này lấy danh sách của ngày hôm trước trên Hugging Face.</span>
          </div>
          <div className="field">
            <label>Múi giờ</label>
            <input className="input" value={s.timezone} onChange={(e) => set('timezone', e.target.value)} />
          </div>
        </div>
        <div className="two-col">
          <div className="field">
            <label>Tự chạy bù (ngày)</label>
            <input className="input" type="number" min={0} max={30} value={s.catch_up_days} onChange={num('catch_up_days')} />
            <span className="hint">Mỗi lượt theo lịch cũng chạy những ngày bị lỡ trong khoảng này (vd. server tắt). Chọn ngày cụ thể ở Tổng quan → Chạy lại ngày.</span>
          </div>
          <div className="field">
            <label>Bài lặp lại</label>
            <label className="check" style={{ marginTop: 6 }}>
              <input type="checkbox" checked={s.show_repeats} onChange={(e) => set('show_repeats', e.target.checked)} />
              Cho bài đã biên mục chiếm chỗ ở ngày mới
            </label>
            <span className="hint">Mặc định tắt: bài lặp chỉ cập nhật upvote, nội dung giữ nguyên, ngày mới lấy bài kế tiếp.</span>
          </div>
        </div>
      </div>

      <div className="card card-body settings-block">
        <h3>Chọn bài</h3>
        <div className="two-col">
          <div className="field">
            <label>Số bài mỗi ngày</label>
            <input className="input" type="number" min={1} max={30} value={s.papers_per_day} onChange={num('papers_per_day')} />
          </div>
          <div className="field">
            <label>Upvote tối thiểu</label>
            <input className="input" type="number" min={0} value={s.min_upvotes} onChange={num('min_upvotes')} />
          </div>
        </div>
        <div className="two-col">
          <div className="field">
            <label>Số lần thử mỗi bài</label>
            <input className="input" type="number" min={1} max={5} value={s.max_attempts} onChange={num('max_attempts')} />
          </div>
          <div className="field">
            <label>Giới hạn mỗi job (phút)</label>
            <input className="input" type="number" min={5} max={120} value={s.job_timeout_min} onChange={num('job_timeout_min')} />
          </div>
        </div>
        <div className="field">
          <label>Từ khoá lọc sơ bộ theo tiêu đề</label>
          <Chips value={s.prefilter_keywords} onChange={(v) => set('prefilter_keywords', v)} placeholder="Thêm từ khoá, Enter" />
          <span className="hint">Tiêu đề chứa từ này bị loại ngay, không tốn lượt agent.</span>
        </div>
      </div>

      <div className="card card-body settings-block">
        <h3>Chủ đề không quan tâm</h3>
        <p className="sec" style={{ fontSize: 14, marginTop: 0 }}>Agent đọc danh sách này và từ chối bài thuộc các chủ đề dưới đây (kèm lý do).</p>
        {s.excluded_topics.map((t, i) => (
          <div className="topic" key={i}>
            <div className="two-col" style={{ gridTemplateColumns: '220px 1fr' }}>
              <input className="input" value={t.name} placeholder="Tên chủ đề" onChange={(e) => set('excluded_topics', s.excluded_topics.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
              <input className="input" value={t.description} placeholder="Mô tả để agent hiểu phạm vi" onChange={(e) => set('excluded_topics', s.excluded_topics.map((x, j) => (j === i ? { ...x, description: e.target.value } : x)))} />
            </div>
            <button className="btn ghost danger" onClick={() => set('excluded_topics', s.excluded_topics.filter((_, j) => j !== i))}>Bỏ</button>
          </div>
        ))}
        <button className="btn" onClick={() => set('excluded_topics', [...s.excluded_topics, { name: '', description: '' }])}>+ Thêm chủ đề</button>
      </div>

      <div className="card card-body settings-block">
        <h3>Animation</h3>
        <div className="field" style={{ maxWidth: 320 }}>
          <label>Dung lượng tối đa (KB)</label>
          <input className="input" type="number" min={50} max={1000} value={s.animation_max_kb} onChange={num('animation_max_kb')} />
        </div>
      </div>

      <div className="card card-body settings-block">
        <h3>Trang công khai (GitHub Pages)</h3>
        <div className="field" style={{ maxWidth: 320 }}>
          <label>Cửa sổ hiển thị (ngày)</label>
          <input className="input" type="number" min={7} max={3650} value={s.public_window_days} onChange={num('public_window_days')} />
          <span className="hint">Chỉ đưa lên trang các ngày digest trong khoảng này. Bài cũ hơn vẫn nằm trong DB và vẫn dùng làm cache.</span>
        </div>
      </div>

      {err && <p className="form-err">{err}</p>}
      <div className="btn-row" style={{ position: 'sticky', bottom: 16 }}>
        <button className="btn primary" onClick={save}>Lưu cài đặt</button>
      </div>
      {toast}
    </>
  );
}
