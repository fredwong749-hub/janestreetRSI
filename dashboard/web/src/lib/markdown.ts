import DOMPurify from "dompurify";
import { Marked } from "marked";

/** GFM markdown → sanitized HTML. Tables are preserved (the K-rule / debate tables are GFM pipe tables). */
const marked = new Marked({ gfm: true, breaks: false, async: false });

export function renderMarkdown(md: string | null | undefined): string {
  if (!md) return "";
  const html = marked.parse(md) as string;
  return DOMPurify.sanitize(html, {
    USE_PROFILES: { html: true },
    FORBID_TAGS: ["style", "script", "iframe", "form", "input"],
    FORBID_ATTR: ["style", "onerror", "onclick"],
  });
}
