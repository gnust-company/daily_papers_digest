import { copyFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { defineConfig, loadEnv, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

/**
 * Two production builds share this config:
 * - Server (frontend/Dockerfile → Caddy): same origin as the API. No env needed; Caddy sends the CSP header.
 * - GitHub Pages: VITE_BASE=/<repo>/ with VITE_DATA=static (JSON from `dp-admin export-static` in
 *   public/data, no API) or VITE_API_BASE=https://<api host>. Pages cannot set
 *   headers, so the CSP goes in a <meta> tag (srcdoc animation iframes inherit it), and
 *   404.html = index.html makes deep links like /<repo>/paper/2611.0001 load the SPA.
 */
function pagesSupport(api: string): Plugin {
  const csp = [
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline'",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    'font-src https://fonts.gstatic.com',
    `img-src 'self' data: blob: ${api}`.trim(),
    `connect-src 'self' ${api}`.trim(),
    "frame-src 'self' about: data:",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
  ].join('; ');
  let outDir = 'dist';
  return {
    name: 'dp-pages',
    configResolved(c) {
      outDir = resolve(c.root, c.build.outDir);
    },
    transformIndexHtml: {
      order: 'pre',
      handler: () => [
        { tag: 'meta', attrs: { 'http-equiv': 'Content-Security-Policy', content: csp }, injectTo: 'head-prepend' },
        { tag: 'meta', attrs: { name: 'referrer', content: 'strict-origin-when-cross-origin' }, injectTo: 'head-prepend' },
      ],
    },
    closeBundle() {
      copyFileSync(resolve(outDir, 'index.html'), resolve(outDir, '404.html'));
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const api = (env.VITE_API_BASE ?? '').replace(/\/$/, '');
  return {
    base: env.VITE_BASE || '/',
    plugins: [react(), ...(api || env.VITE_DATA === 'static' ? [pagesSupport(api)] : [])],
    // In dev, /api goes to the FastAPI server (uvicorn on :8000). On the server Caddy does the same.
    server: {
      port: 5173,
      host: '127.0.0.1',
      proxy: { '/api': { target: env.DP_API ?? 'http://127.0.0.1:8000', changeOrigin: false } },
    },
  };
});
