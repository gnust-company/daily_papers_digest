import { apiUrl } from './config';

/**
 * Admin API client. Auth is a bearer token (from POST /api/admin/login) kept in localStorage:
 * the UI may be served from GitHub Pages, a different site than the API, so no cookies.
 * Writes also carry X-DP-Admin (defence in depth).
 */

const TOKEN_KEY = 'dp_admin_token';

export const adminToken = {
  get: (): string | null => {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  },
  set: (t: string | null) => {
    try { t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY); } catch { /* private mode */ }
  },
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public problems: string[] = [],
  ) {
    super(message);
  }
}

async function call<T>(method: string, url: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (method !== 'GET') headers['X-DP-Admin'] = '1';
  const token = adminToken.get();
  if (token && url.startsWith('/api/admin/')) headers.Authorization = `Bearer ${token}`;
  const r = await fetch(apiUrl(url), { method, headers, body: body === undefined ? undefined : JSON.stringify(body), credentials: 'omit' });
  if (r.status === 401 && url !== '/api/admin/login') {
    adminToken.set(null);
    window.dispatchEvent(new Event('dp-unauthorized'));
  }
  if (!r.ok) {
    let detail = `${r.status}`;
    let problems: string[] = [];
    try {
      const j = await r.json();
      detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail);
      problems = j.problems ?? [];
    } catch {
      /* not json */
    }
    throw new ApiError(r.status, detail, problems);
  }
  return r.status === 204 ? (undefined as T) : r.json();
}

export const api = {
  get: <T>(url: string) => call<T>('GET', url),
  post: <T>(url: string, body: unknown = {}) => call<T>('POST', url, body),
  put: <T>(url: string, body: unknown) => call<T>('PUT', url, body),
};

export function errText(e: unknown): string {
  if (e instanceof ApiError) return e.problems.length ? e.problems.join(' ') : e.message;
  return e instanceof Error ? e.message : String(e);
}

// ----------------------------------------------------------------- types

export interface RunRow {
  id: number;
  date: string;
  trigger: 'schedule' | 'catch_up' | 'backfill' | 'manual';
  status: 'running' | 'done' | 'error';
  fetched: number;
  error: string;
  accepted: number;
  rejected: number;
  started_at: string | null;
  finished_at: string | null;
}

export interface BoardEntry {
  paper_id: string;
  title: string;
  rank: number;
  upvotes: number;
  status: 'candidate' | 'queued' | 'accepted' | 'repeat' | 'rejected' | 'failed';
  reason: string;
  decided_by: string;
  job: { id: number; status: string; attempt: number; runner: string | null; worker: string | null; started_at: string | null; finished_at: string | null } | null;
}

export interface RunnerReport {
  installed: boolean;
  version: string;
  auth_ok: boolean | null;
  detail: string;
}

export interface WorkerConfig {
  concurrency: number;
  timeout_min: number;
  runners: Record<string, { enabled: boolean; model: string; extra_args: string[] }>;
  order: string[];
}

export interface WorkerRow {
  id: number;
  name: string;
  config: WorkerConfig;
  runners: Record<string, RunnerReport>;
  last_seen: string | null;
  revoked: boolean;
  created_at: string | null;
}

export interface Overview {
  runs: RunRow[];
  board: { date: string; run: RunRow | null; entries: BoardEntry[] } | null;
  missing: string[];
  missing_30: string[];
  next_run: string | null;
  workers: WorkerRow[];
}

export interface JobRow {
  id: number;
  date: string;
  paper_id: string;
  title: string;
  status: 'queued' | 'running' | 'done' | 'rejected' | 'failed' | 'cancelled';
  attempt: number;
  runner: string | null;
  model: string | null;
  worker: string | null;
  error: string;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
}

export interface JobEvent {
  id: number;
  kind: string;
  text: string;
  ts: string | null;
}

export interface TagRequest {
  id: number;
  kind: 'new' | 'rename';
  name: string;
  reason: string;
  tag_id: number | null;
  tag_name: string | null;
  status: string;
  decision_reason: string;
  requested_by: string;
  paper_id: string | null;
  created_at: string | null;
}

export interface AdminTag {
  name: string;
  count: number;
  aliases: string[];
  status: 'approved' | 'pending';
}

export interface Settings {
  daily_time: string;
  timezone: string;
  papers_per_day: number;
  min_upvotes: number;
  max_attempts: number;
  job_timeout_min: number;
  catch_up_days: number;
  show_repeats: boolean;
  prefilter_keywords: string[];
  excluded_topics: { name: string; description: string }[];
  animation_max_kb: number;
  public_window_days: number;
}

export const RUNNER_LABEL: Record<string, string> = { kimi: 'Kimi Code', claude: 'Claude Code' };

export function ago(iso: string | null): string {
  if (!iso) return '—';
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return `${Math.max(0, Math.round(s))} giây trước`;
  if (s < 3600) return `${Math.round(s / 60)} phút trước`;
  if (s < 86400) return `${Math.round(s / 3600)} giờ trước`;
  return `${Math.round(s / 86400)} ngày trước`;
}

export function duration(a: string | null, b: string | null): string {
  if (!a) return '—';
  const s = Math.max(0, ((b ? new Date(b) : new Date()).getTime() - new Date(a).getTime()) / 1000);
  return s < 60 ? `${Math.round(s)}s` : `${Math.floor(s / 60)}m ${String(Math.round(s % 60)).padStart(2, '0')}s`;
}
