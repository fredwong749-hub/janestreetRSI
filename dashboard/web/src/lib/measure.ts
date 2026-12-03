/**
 * App measurement (DASH-UX-004 README regions table). Loaded only with `?measure=1` (code-split, never in a normal
 * session). It polls from boot until the primary view has painted (first data row, or the empty / error state) and
 * records that time; after the page settles it writes a JSON report into `<pre id="qvr-measure">` that a headless
 * `chrome --dump-dom` reads: regions on screen (must be 1 or 2), rows visible in the primary table, its row capacity,
 * page overflow, and the time to first paint of the primary view.
 */
export interface MeasureReport {
  url: string;
  app: string | null;
  vw: number;
  vh: number;
  /** `data-region` elements on screen: primary (+ detail). */
  regions: string[];
  /** Data rows of the primary table fully inside its scroll viewport. */
  rowsVisible: number;
  /** Rows the primary table's viewport can show (body height / row height). */
  capacity: number;
  /** ms from navigation start until the primary view showed data (or its empty / error state); null = never. */
  firstPaintMs: number | null;
  pageOverflowPx: number;
  /** Multi-pane leftovers: should be 0. */
  paneGrids: number;
}

let firstPaint: number | null = null;

function painted(): boolean {
  const p = document.querySelector('[data-region="primary"]');
  if (!p) return false;
  if (p.querySelector('tr.r, svg [data-cell], [data-state="empty"], [role="alert"]')) return true;
  return false;
}

function report(): MeasureReport {
  const p = document.querySelector<HTMLElement>('[data-region="primary"]');
  const sc = p?.querySelector<HTMLElement>(".prt-scroll");
  let rowsVisible = 0;
  let capacity = 0;
  if (sc) {
    const r = sc.getBoundingClientRect();
    const head = sc.querySelector("thead")?.getBoundingClientRect().height ?? 0;
    const row = sc.querySelector<HTMLElement>("tr.r")?.getBoundingClientRect().height ?? 28;
    capacity = Math.floor((r.height - head) / row);
    sc.querySelectorAll<HTMLElement>("tr.r").forEach((tr) => {
      const t = tr.getBoundingClientRect();
      if (t.top >= r.top + head - 1 && t.bottom <= r.bottom + 1 && t.height > 0) rowsVisible++;
    });
  }
  const doc = document.documentElement;
  return {
    url: location.pathname + location.search,
    app: document.querySelector("[data-app]")?.getAttribute("data-app") ?? null,
    vw: innerWidth,
    vh: innerHeight,
    regions: [...document.querySelectorAll<HTMLElement>("[data-region]")].map((e) => e.dataset.region ?? "?"),
    rowsVisible,
    capacity,
    firstPaintMs: firstPaint,
    pageOverflowPx: Math.max(0, Math.max(doc.scrollHeight, document.body.scrollHeight) - innerHeight),
    paneGrids: document.querySelectorAll(".k-app, [data-pane], [data-tile]").length,
  };
}

export function run(delayMs = 6000) {
  const poll = setInterval(() => {
    if (firstPaint === null && painted()) {
      firstPaint = Math.round(performance.now());
      clearInterval(poll);
    }
  }, 16);
  setTimeout(() => {
    clearInterval(poll);
    const pre = document.createElement("pre");
    pre.id = "qvr-measure";
    pre.style.display = "none";
    pre.textContent = JSON.stringify(report());
    document.body.appendChild(pre);
  }, delayMs);
}
