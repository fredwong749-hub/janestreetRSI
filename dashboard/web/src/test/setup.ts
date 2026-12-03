import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";
import { clearApiCache } from "../api/client";

afterEach(() => {
  cleanup();
  clearApiCache(); // the stale-while-revalidate cache must not leak between tests
  try {
    localStorage.clear();
  } catch {
    /* ignore */
  }
});

// jsdom lacks these; the app degrades gracefully without them but some libraries probe for them.
if (typeof window !== "undefined") {
  window.scrollTo = (() => {}) as typeof window.scrollTo;
  if (!window.matchMedia)
    window.matchMedia = ((q: string) => ({
      matches: false,
      media: q,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    })) as unknown as typeof window.matchMedia;
}
