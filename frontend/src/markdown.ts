import DOMPurify from 'dompurify';
import { marked } from 'marked';

marked.setOptions({ gfm: true, breaks: false });

/** Render agent-written markdown to sanitised HTML. */
export function md(src: string): string {
  return DOMPurify.sanitize(marked.parse(src, { async: false }) as string);
}
