/// <reference types="vite/client" />

declare module 'dompurify' {
  const DOMPurify: { sanitize(html: string): string };
  export default DOMPurify;
}

declare module 'd3-force-3d' {
  // Minimal surface used by TagCloud3D (API mirrors d3-force with a dimensions arg).
  /* eslint-disable @typescript-eslint/no-explicit-any */
  export function forceSimulation(nodes?: any[], numDimensions?: number): any;
  export function forceLink(links?: any[]): any;
  export function forceManyBody(): any;
  export function forceCenter(x?: number, y?: number, z?: number): any;
}

interface ImportMetaEnv {
  /** 'mock' = static JSON from scripts/build_mock_data.py */
  readonly VITE_DATA?: string;
  /** API origin when the UI is served elsewhere (GitHub Pages). Empty = same origin. */
  readonly VITE_API_BASE?: string;
  /** 'false' = leave the admin section out of the build (public GitHub Pages site). */
  readonly VITE_ADMIN?: string;
}
