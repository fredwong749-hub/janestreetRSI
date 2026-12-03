note_id: R-Peer-005
claim: The only pictures of Jane Street-authored UIs that exist in public are their own open-source demos: the
       incr_dom `ts_gui` trading-system mock (2019; PNG + GIF in the repository) and the Bonsai `multi_select` widget
       screenshot. They show ONE table per application filling the window, a single search box above it, column
       groups ("Edge data | Market data | Trade data"), generous row height (≈ 43 px at 1202 px width), plain light
       surfaces with 1-px borders, a blue focused row with a green focused cell, purple flash on changed cells, and a
       keyboard help menu (Ctrl+? / F1). No dashboard of many panes; no tiles; no charts. There are no public photos
       of Jane Street's internal screens; press pieces only say traders want "everything from the keyboard".
source: https://raw.githubusercontent.com/janestreet/incr_dom/master/example/ts_gui/ts_gui_behavior.png and
       https://user-images.githubusercontent.com/21294/50786676-2fe38880-1282-11e9-859d-7f2c596473c2.gif (README of
       example/ts_gui, retrieved 2026-11-15; copies in ~/quant/refs/js-pictures/ and the OneDrive docs/js-pictures/);
       bonsai v0.17.0 `web_ui/multi_select/screenshot.png`; efinancialcareers 2023 ("traders want to reach everything
       from the keyboard"); Kado theme constants (R-Peer-004) are the 2023 dark successor of this look.
grade: PRIMARY (Jane Street's own repository images); WEAK for the press line.
relevance: DASHBOARD condensation (user 2026-11-15: "too many windows all together, hard to see; this is not a J-style").
usable_as: the visual reference for DASH-UX-004 — one primary table per screen, search box, keyboard help, detail on demand.

## What the pictures say, concretely
1. One application = one job = one table. The ts_gui window is: search box (top, centred, large), a one-line keyboard
   hint, then the table; nothing else. Column groups are two-level headers. ~13 rows visible at 765 px height.
2. Focus is the UI: blue row + green cell; editing happens in place; help is a keyboard overlay, not a sidebar.
3. Change is shown by a flash (purple), not by badges or colours on the whole row.
4. Surfaces are quiet: white/grey, 1-px borders, dark-grey text, no accent except focus and flash.
5. Density comes from the data, not from cramming panes: the row height is generous; the table is wide.

## Consequence for our dashboard (R-Peer-004 §"what this changes" is amended)
The DASH-UX-003 layout (8 panes on the Overview, 4-6 panes per route) is the opposite of the pictures. Condense:
every route becomes one primary table (or one chart with its table) with a search box and a keyboard help overlay;
detail opens as ONE side pane on Enter and closes on Esc; sub-views are separate "apps" in the palette/rail, not
simultaneous panes; the Overview is a single status table (≈ 20 rows: what the loop is doing now). Row height 28 px,
13-px text; Kado colours stay (dark default, the ts_gui-like light theme available), one thin devbar.
