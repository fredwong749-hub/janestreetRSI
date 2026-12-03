note_id: R-Peer-006
claim: The Bloomberg Terminal look is a strict, consistent visual grammar readable from two public photographs of real
       screens (Wikimedia Commons, CC licences; copies in ~/quant/refs/bloomberg-pictures/): black background; a thin
       top strip with the security/context and the "Related Functions Menu"; a RED function bar carrying "1) Actions
       2) Settings" on the left and the function's title right-aligned in white; amber/orange section labels and
       column headers; data in white; green/red only for up/down changes; yellow-filled input fields with dark text;
       EVERYTHING ADDRESSABLE IS NUMBERED ("21) Jun16", "4) Futures 5) Spreads 6) Strategies", "300) Edit Panel") so
       the keyboard can jump to it; numbered tabs for sub-views; a bottom line of amber news/ticker text; a small
       crisp monospaced-looking font; dense tables with 20+ rows per screen; blue highlight for the selected row.
       The keyboard has colour-coded function keys and a <GO> key (Enter) that runs a typed mnemonic (e.g. "CLM6 Comdty
       CT <GO>"); Bloomberg calls the amber-on-black its "strongest hallmark" and insists on being "religiously consistent".
source: photos: https://commons.wikimedia.org/wiki/File:Bloomberg_Terminal_Museum.jpg (CC BY 2.0) and
       https://commons.wikimedia.org/wiki/File:Bloomberg_Terminal.jpg (CC BY-SA 4.0), retrieved 2026-11-15;
       IEEE Spectrum "The Bloomberg Terminal" (colour-coded, labelled function keys; "presented mostly in tabular form");
       UX Magazine "The impossible Bloomberg makeover" (quotes Bloomberg: "We have to be religiously consistent",
       "You can see a Bloomberg from a mile away"); Fast Company 2015 (amber-on-black default, dense tabular data;
       page blocked to fetch, cited from the search snippet — SECONDARY).
grade: PRIMARY for what the photographs show; SECONDARY for the press quotes.
relevance: DASHBOARD restyle (user 2026-11-15: "bloomberg style then").
usable_as: the visual + interaction grammar for DASH-UX-004 (amended): keep "one function = one screen", adopt the
       Bloomberg grammar below.

## The grammar (what the photos show, element by element)
| element | Bloomberg | our mapping |
|---|---|---|
| background | pure black | `#000000` |
| context strip (top) | small white text: security, exchange; "Related Functions Menu"; message/status icons right | app context: snapshot id, as-of, api/jobs; "Related functions" = palette |
| function bar | RED bar; left "1) Actions 2) Settings"; right the function title in white | red `#b00020`-ish bar: left numbered actions, right the APP title |
| command line | typed mnemonic + <GO> (Enter) | a command line at the very top: `HYPO <GO>`, `RUNS <GO>`, `LDGR 185 <GO>`, `DATA options_eod <GO>`; Enter = GO; the palette becomes the autocomplete of this line |
| section labels / headers | amber/orange | `#ff9f1c` (labels), `#f5a623` headers |
| data text | white / light grey | `#e6e6e6` |
| numbered items | every row/tab/action has "N)" | row numbers "1) … 99)" in the first column; typing a number + GO jumps; tabs "21) Overview 22) Comp Sheets …" |
| inputs | yellow field, dark text | `#ffd21f` background, `#111` text, amber label on the left |
| up/down | green / red | `#00e676` / `#ff5252`, only for signed changes and PASS/FAIL |
| selection | blue row | `#1a4fa3` row background, white text |
| links / secondary highlight | cyan | `#3ec6ff` |
| bottom line | amber ticker/news | status line: focused item, counts, last update, key hints; optional scrolling event ticker from the hub |
| font | crisp, monospaced look | a bundled monospace (IBM Plex Mono or JetBrains Mono via npm, offline), 12-13 px, no anti-aliased thin weights |
| density | 20-40 rows per screen, columns tight, no padding beyond 2-4 px | rows 20-22 px |
| chrome | none: no cards, no shadows, no rounded corners, no icons except tiny status glyphs | same |
| multi-panel | panels exist ("Expand Panel") but one function dominates; numbered | keep ONE function per screen (DASH-UX-004 model); optional numbered sub-tabs |
