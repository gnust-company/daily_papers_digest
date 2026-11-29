/**
 * Where the API lives.
 * - Same origin (Caddy on the server, Vite proxy in dev): VITE_API_BASE unset → "/api/...".
 * - GitHub Pages: VITE_API_BASE=https://<api host> at build time; the API allows that origin via CORS.
 */
export const API_BASE = (import.meta.env.VITE_API_BASE ?? '').replace(/\/$/, '');

export function apiUrl(path: string): string {
  return path.startsWith('/api') ? API_BASE + path : path;
}

/** Static files under Vite's base (GitHub Pages serves the site from /<repo>/). */
export function assetUrl(path: string): string {
  return import.meta.env.BASE_URL.replace(/\/$/, '') + path;
}
