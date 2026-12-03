note_id: R-Peer-004
claim: Jane Street's internal web UIs are built on Bonsai with the firm's own theme "Kado" (open source, MIT, in the
       bonsai repository): a dark-by-default, low-chroma, information-dense system — Inter with tabular figures, one
       accent blue (#1ba1f2), near-black page and panel surfaces, 1-px bordered zebra tables with a bold 0.9 em header
       and 0.3 em × 0.5 em cell padding, a plum focused-row colour, four reserved intent colours (info/success/warning/
       error), "cards" that are just bordered panels with a title strip, tab buttons in an hbox, a striped "devbar"
       strip for environment warnings, and a partial-render table with column groups, single-column sort, as-you-type
       filtering and keyboard row/cell focus. Nothing public shows a Jane Street screenshot; the constants below are
       the firm's own code.
source: janestreet/bonsai v0.17.0 (MIT), files `web_ui/kado/src/kado.ml`, `top_level_styles.ml`, `cards.ml`, `tabs.ml`,
       `buttons.ml`, `devbar.ml`; `web_ui/view/src/{constants,table,theme}.ml`; `web_ui/partial_render_table/src/*.mli`
       (tarball https://github.com/janestreet/bonsai/archive/refs/tags/v0.17.0.tar.gz, retrieved 2026-11-15; examples
       `examples/kado_specific`, `partial_render_table_*`, `split_pane`, `query_box`, `form_table`, `panels`, `tabs`);
       incr_dom `example/ts_gui` README (10,000-row trading-system mock: ~35 rows in the DOM, cells "flash purple" on
       change, focused cell green / row blue, inline edit, as-you-type search, one-column sort, keyboard help menu);
       Signals & Threads "Building tools for traders" (density "six pixels high", "traders don't ever want to touch
       their mouse", desk-wide configuration) and "Building a UI framework" (single-page apps over a persistent socket;
       tables that sort/filter "hundreds of thousands of rows" rendering a small subset); HN thread on Bonsai
       (secondhand: "traders prefer extraordinarily little whitespace", "utility and information density over design").
grade: PRIMARY for the Kado constants and the PRT behaviours (Jane Street's own code); PRIMARY for the podcast quotes;
       SECONDARY/WEAK for the HN remarks. The composition into page layouts below is the coordinator's inference.
relevance: DASHBOARD redesign (user 2026-11-15: "uiux 还不是 jane street 内部的设计 … 重新设计").
usable_as: design-system source for DASH-UX-002 — copy the constants verbatim; keep the dataviz method for chart series.

## Kado constants (verbatim from kado.ml / top_level_styles.ml)

| role | dark (default, theme name "kado") | light ("kado (light)") |
|---|---|---|
| page background | `#1a1d21` | `#e5e2de` |
| primary foreground | `#d1d2d3` | `#101c28` |
| extreme (panel / card body) | bg `#14181c`, fg `#e2e3e4` | bg `#f0eeec`, fg `#101c28` |
| extreme_primary_border (panel, table body borders) | `#313943` | `#313943` |
| table header row | bg `#0b0e11`, fg primary | bg `#312516`, fg `#f7dec5`; header border `#775a34` |
| table even row / odd row | `#21242a` / page bg | `#d9d0c4` (fg `#070e16`) / page bg |
| focused row & cell | bg `#4b3038`, border `#774856` | bg `#7D648A` |
| accent / selection / info | `#1ba1f2` (text black) | same |
| success / warning / error | `#57c961` (black) / `#ffbe01` (black) / `#f2581b` (white) | same |
| form error / tooltip | error text `#f54646`, error msg black on pink; tooltip black on azure, border darkblue | same |
| font | `'Inter', sans-serif`; documented features tnum (tabular numbers), zero (slashed zero), ss02, cv09; small 0.8 em, large 1.2 em | same |
| code editor theme | Nord | Solarized light |
| tables (view/table.ml) | `border-collapse: collapse`; header `font-weight: bold; font-size: 0.9em; padding: 0.3em 0.5em; border: 1px solid header-header-border`; body cells `padding: 0.3em 0.5em; border: 1px solid body-body-border`; zebra via nth-child | same |
| cards (cards.ml) | title strip in `extreme` colours with `extreme_primary_border`; an intent gives the strip the intent colour | same |
| tabs (tabs.ml) | tab buttons in an hbox with 0.5 em gap; selected class | same |
| devbar (devbar.ml) | a strip of repeated text in an intent colour (used to mark dev/test environments) | same |
| buttons | extreme colours; disabled = subtle stripes in the even-row colour | same |
| `::selection` | `#1ba1f2` with white text; `accent-color: #1ba1f2`; `box-sizing: border-box` everywhere; CSS in `@layer kado.app` | same |

## Behaviours (partial_render_table + ts_gui)

- Only rows in view are rendered (≈ 35 `<tr>` for 10,000 rows); header groups (`Column.group ~label`), one sortable
  column at a time (click header; reversed on second click), as-you-type filter, `Focus.By_row` / `By_cell` with the
  focused row kept in view, inline editable cells on the focused row, a help menu listing the shortcuts, cells flash
  on change. Column widths measured from the header. Everything reachable from the keyboard.
- Apps are single pages over a persistent connection; the UI reacts to streams (positions, prices) incrementally.
- Configuration is desk-wide, not per user; alerts are the attention mechanism; thresholds are tunable intraday.

## What this changes in our dashboard (design decisions for DASH-UX-002)

1. Replace the dataviz-palette SURFACES with Kado's (dark default); keep the dataviz categorical/diverging series
   palette for chart marks (validated), but render chart text/grid in Kado foreground tokens.
2. Remove card-with-shadow and whitespace layouts: panels tile edge to edge inside resizable split panes; every panel
   has a Kado title strip; no page margins beyond 4 px; base font 12 px Inter with tnum/zero; rows ≈ 24 px.
3. Tables become PRT-like: column groups, single-column sort, as-you-type filter box per table, row + cell focus with
   Kado focus colours, flash-on-change for live cells, sticky header, ≥ 40 rows per screen, numbers right-aligned.
4. The honesty banners become Kado devbars (warning intent): "UNVALIDATED · N = 0 · SIMULATION".
5. Navigation: a thin top bar (app name, snapshot, as-of, api/jobs status) + a command palette (`:` / `Ctrl-K`,
   query-box typeahead over pages, tables, instruments, hypotheses, runs); the sidebar collapses to a rail.
6. Forms follow Kado form tables (label | input rows), errors as toggles in `#f54646`, tooltips azure.
7. Status/intent colours reserved for state, never for series.
