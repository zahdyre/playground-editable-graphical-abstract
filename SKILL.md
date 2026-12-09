---
name: editable-graphical-abstract
description: Produce a source-verifiable, single-page graphical abstract (schematic, mechanism, flowchart, chart panels) from provided scientific materials, with layered editable SVG, embedded-font PDF, 300-dpi PNG, per-element source mapping, units, legends, export checks, and a result.json that echoes every output_contract field plus case_id. Use for graphical abstracts, mechanism or pathway diagrams, chart re-plots, and any figure whose entities, relations and numbers must trace back to source files. Do not use for prose writing or statistical analysis.
---

# Editable Graphical Abstract Skill

This skill turns scientific materials into a single-page, fully auditable
graphical abstract. Hard rules, in priority order:

1. **Everything drawn comes from a source.** Every entity, relation, chart
   series, legend entry and scale bar carries `source_ref` pointing into
   `sources.json` (e.g. `"paper.pdf#p3"` with page/line evidence kept in the
   spec's `evidence` strings) or `"case:task.md"` for the case's own
   requirements. Never invent a number, a pathway step or a colour meaning.
2. **Editable source first.** The primary deliverable is `figure.svg` with
   named layers and editable text, regenerated deterministically from a
   declarative `figure_spec.json`. PDF and PNG are exports, not sources of truth.
3. **Honest status.** Missing data, ambiguous entities and failed checks are
   reported in `result.json`, not silently patched.

## Runtime layout

| Path | Meaning |
|------|---------|
| `/input/case.json`, `/input/task.md` | Original case: task + output contract. Read them first. |
| `/input/**` | Case materials (PDF papers, CSV/XLSX data, figures, text). |
| `/app/work` | Working files (extraction, specs, drafts). |
| `/app/output` | Final deliverables (see "Deliverables"). |
| `SKILL_DIR` | Directory containing this SKILL.md; the scripts below live beside it (`ga_extract.py`, `ga_render.py`, `ga_check.py`). |

## Workflow (phases, with command budget)

Total budget: 64 model requests, 900 s. Expected spend: extraction 1-2
requests, spec authoring 3-6 requests, render+check loop 2-4 requests,
result.json 1-2 requests. Save partial deliverables to `/app/output` as soon
as `figure.svg` first renders.

### Phase 0 — Read the contract (1 request)
Read `/input/case.json` and `/input/task.md` completely. Record:
- `case_id` (exact value from case.json);
- the **output_contract** object (field names may vary per case) — every one
  of its fields must appear in the final `result.json`;
- any figure-type or format requirements (size, dpi, target format);
- any explicit constraints (e.g. "redraw Figure 3", "plot the actual data").
Also list `/input` recursively so you know which materials exist.

**Immediately after Phase 0** (same or next request), write a
`/app/output/result.json` skeleton so a valid result always exists, even if
time runs out later:
```json
{
  "case_id": "<from case.json>",
  "<every output_contract field>": null,
  "status": "partial",
  "summary": "started",
  "outputs": {}, "sources": [], "uncertainties": [],
  "change_records": [{"version": 0, "change": "skeleton written",
                      "reason": "early save", "check": "none"}],
  "checks": {"verdict": "not-yet-run"}
}
```
Then update it at the end of every phase. If fewer than 300 s remain at any
point, stop improving, finalize `result.json` honestly (status "partial"
plus limits) and make sure `figure.svg`/`figure.pdf`/`figure.png` and the
check report exist in whatever state they are.

### Phase 1 — Extract evidence (1-2 requests)
```bash
mkdir -p /app/work && cd /app/work
python3 "$SKILL_DIR/ga_extract.py" /input /app/work
```
If `$SKILL_DIR` is not set, locate the scripts next to this SKILL.md
(`/skills/weekly-skill` in the evaluation container) or with
`find / -name ga_extract.py 2>/dev/null | head -1`. Set
`GA_SKIP_IMAGES=1` when fewer than 600 s remain (skips PDF page-image
rendering).
Read `sources.json` and the extracted text under `/app/work/extracted/`.
The script tries `pdftotext`, PyMuPDF, pypdf; renders PDF pages to PNG when
there is no text layer. If a needed page image exists, view it; if the text
is a scan and OCR is required, use the environment's OCR tool on the rendered
pages and append the OCR text to `/app/work/extracted/<name>.txt`.

Record in memory: the paper's research question, method steps, key entities,
the specific figure/table the case asks for, and every number you plan to
draw (with page/line locations). Prefer quoting exact sentences for
`evidence` fields.

### Phase 2 — Author the spec (3-6 requests)
Write `/app/work/figure_spec.json` from the template below. With
`"layout": "auto"` you do not need coordinates: panels are placed in reading
order by `role`, and schematic entities auto-arrange in a chain. Everything
you do not fill in gets a sensible default. **Derive every label and number
from the extracted materials** — the example under `SKILL_DIR/examples/`
shows the shape only, never copy its content.

```json
{
  "title": "<one line: the study's main claim, from the abstract/conclusion>",
  "layout": "auto",
  "canvas": {"width_mm": 180, "height_mm": 210},
  "meta": {"source_paper": "<relpath of the main paper, as in sources.json>"},
  "panels": [
    {
      "id": "p1", "role": "question", "kind": "schematic",
      "title": "Question", "caption": "<what this panel shows>",
      "source_ref": "<relpath>#p<page>",
      "entities": [
        {"id": "q1", "label": "<research object, from Materials>", "color": "blue",
         "evidence": "<short quote from the source>"},
        {"id": "q2", "label": "<open question, from Introduction>", "color": "orange",
         "evidence": "<short quote>"}
      ],
      "relations": [{"id": "q1q2", "from": "q1", "to": "q2", "label": "<the unknown link>",
                     "evidence": "<short quote>"}],
      "legend": {"entries": [
        {"color": "blue", "text": "<what blue is>"},
        {"color": "orange", "text": "<what orange is>"}
      ]}
    },
    {
      "id": "p2", "role": "method", "kind": "mechanism",
      "title": "Method", "caption": "<what this panel shows>",
      "source_ref": "<relpath>#p<page>",
      "entities": [
        {"id": "m1", "label": "<step 1>", "shape": "rounded", "color": "green"},
        {"id": "m2", "label": "<step 2>", "shape": "rounded", "color": "green"},
        {"id": "m3", "label": "<step 3>", "shape": "rounded", "color": "cyan"}
      ],
      "relations": [
        {"id": "m12", "from": "m1", "to": "m2", "label": "<action>"},
        {"id": "m23", "from": "m2", "to": "m3", "label": "<action>"}
      ]
    },
    {
      "id": "p3", "role": "result", "kind": "chart", "type": "bar",
      "title": "Result", "caption": "<what this panel shows>",
      "source_ref": "<data file relpath>",
      "data": {"file": "<relpath of the CSV/XLSX>", "x_column": "<col>",
               "y_columns": ["<value col>"], "errors_column": "<sd col if present>"},
      "x_label": {"text": "<what x is>", "unit": "<unit>"},
      "y_label": {"text": "<what y is>", "unit": "<unit>"},
      "color": "blue", "legend": false
    },
    {
      "id": "p4", "role": "conclusion", "kind": "text",
      "title": "Conclusion", "source_ref": "<relpath>#p<page>",
      "text": "<one or two sentences: what the study concludes, WITH the key numbers and units from the paper>",
      "fontsize": 8
    }
  ],
  "footnote": "<paper citation / figure source note>"
}
```

**Evidence rule:** fill `evidence` (a short verbatim quote or "Table 2, row 3" style
location) on the elements that carry the study's key claims — at least 3
across the spec, always including every number in the conclusion text.
`ga_check` enforces a minimum of 3 evidence strings. **Conclusion rule:** the
conclusion text must contain the key quantitative finding (number + unit); if
the paper is genuinely qualitative, set `"qualitative": true` on the panel
instead.

If the case asks to redraw a specific original figure (e.g. Figure 3):
make the `method` or `result` panel redraw that figure's content
(entities = its objects/cells/steps, a scalebar when it shows microscopy),
and add an extra `kind: "image"` panel embedding the original page image for
side-by-side comparison (`"file"` = the rendered page PNG from
`/app/work/extracted/`). When the original figure has labelled sub-panels
(Fig. 3A, 3B, ...), draw **one panel per sub-figure**, keep the original
letters in the panel titles (e.g. `"Fig. 3A: ..."`), and preserve the
original left-to-right reading order of the sub-figures.

### Phase 3 — Render (1 request)
```bash
python3 "$SKILL_DIR/ga_render.py" /app/work/figure_spec.json /app/output
```
Produces `/app/output/figure.svg`, `figure.pdf`, `figure.png`,
`render_log.json`. **Always view `figure.png` with the image tool next** —
before Phase 4 — and note anything unreadable or wrong.

### Phase 4 — Verify and fix (2-4 requests)
```bash
python3 "$SKILL_DIR/ga_check.py" /app/work/figure_spec.json /app/output /app/work/sources.json
```
Read `check_report.json`. For every `fail` record, fix the spec (or, if the
failure is a genuine source gap, record it under `uncertainties` instead of
faking data) and re-render. **Exit condition:** no `fail` records, or every
remaining `fail` is documented in `result.json.uncertainties`. Confirm the
figure is legible and the reading order is question → method → result →
conclusion.

### Phase 5 — Assemble result.json (1-2 requests)
Write `/app/output/result.json` (schema in "result.json" section), plus
`/app/output/provenance.md` (human-readable source mapping and change log).

## figure_spec.json schema

Top level:
```json
{
  "title": "one-line main claim of the figure",
  "layout": "auto",
  "canvas": {"width_mm": 180, "height_mm": 210},
  "panels": [ /* 1..6 panels */ ],
  "footnote": "conditions, citation of the source paper, skill version",
  "meta": {"author": "", "source_paper": "", "created": ""}
}
```
`"layout": "auto"` assigns `region` and entity positions automatically by
`role` (question / method / result / conclusion / panel): a 2x2 grid in
reading order with conclusion as a bottom strip. Omit it only if you hand
-place every panel with `region` = `[x0, y0, width, height]` (fractions).

Panel (kind `schematic`, `flowchart`, `mechanism`, `chart`, `image`, `text`
or `legend`):
```json
{
  "id": "p1", "role": "question", "kind": "schematic",
  "region": [0.02, 0.60, 0.96, 0.38],
  "title": "Panel title", "caption": "one-sentence caption",
  "xlim": [0, 1000], "ylim": [0, 800],
  "entities": [{
    "id": "e1", "label": "Entity name", "shape": "rounded",
    "x": 150, "y": 400, "w": 220, "h": 80,
    "color": "blue", "fontsize": 9,
    "source_ref": "paper.pdf#p3", "evidence": "Materials, p.3, para 2"
  }],
  "relations": [{
    "id": "r1", "from": "e1", "to": "e2", "style": "arrow",
    "label": "activates", "color": "#333333", "arc": 0.0,
    "source_ref": "paper.pdf#p3", "evidence": "Fig. 3 arrow A"
  }],
  "scalebars": [{"x": 800, "y": 60, "length": 100, "unit": "um",
                  "value": 10, "label": "10 µm",
                  "source_ref": "paper.pdf#fig3", "evidence": "scale bar in original Fig. 3"}],
  "legend": {"entries": [
    {"color": "blue", "text": "what blue means", "source_ref": "...", "evidence": "..."}
  ]}
}
```
In `layout: auto` mode, omit `x/y/w/h` on entities (auto chain layout) and
omit `region` on panels. `source_ref` set on a panel is inherited by every
element inside it; set it per element only where a different page is the
source. `evidence` is optional but recommended for key numbers.

Panel kind `chart`:
```json
{
  "id": "p2", "kind": "chart", "type": "bar|line|scatter|box",
  "region": [0.02, 0.10, 0.55, 0.45],
  "data": {
    "file": "data.csv",            // relative to /app/work, from /input
    "x_column": "condition", "y_columns": ["mean"]
  },
  "x_label": {"text": "Condition", "unit": ""},
  "y_label": {"text": "Relative viability", "unit": "%"},
  "legend": true, "title": "..."
}
```
Inline data (`"data": {"x": [...], "series": [{"label": ..., "values": [...],
"errors": [...], "color": "blue", "source_ref": "..."}]}`) is allowed when the
case provides values in text; prefer `"file"` when a real CSV/XLSX exists.
Every series carries `source_ref`.

Panel kind `text`: `{"text": "...", "fontsize": 8, "align": "left|center|right",
"title": "Conclusion", "source_ref": "..."}` — a wrapped paragraph panel for
the conclusion / takeaways strip.

Panel kind `image`: `{"file": "path relative to /app/work", "caption": "...",
"source_ref": "..."}` — embeds an original figure page for direct comparison
alongside your redraw.

### Palette and encoding rules
- Colours are **named keys** from the fixed colour-blind-safe palette:
  `blue #0072B2`, `orange #E69F00`, `green #009E73`, `red #D55E00`,
  `purple #CC79A7`, `cyan #56B4E9`, `yellow #F0E442`, `gray #999999`.
  Do not invent hex colours; the renderer maps keys to hex.
- One meaning per colour across the whole figure; the legend must cover every
  semantic colour used and contain no unused entries (`ga_check` enforces
  this).
- Numbers drawn in charts come verbatim from extraction; values read from a
  figure image must be marked in `evidence` as "read off Fig. X" and listed
  under `uncertainties` if the plot was read by eye.
- Units are mandatory on chart axes and scale bars.
- Arrow direction = causality/flow direction from the source; do not flip it.

### Layout rules
- Reading order question → method → result → conclusion, top-left to
  bottom-right; `region` is `[x0, y0, width, height]` in fractions of the
  canvas (matplotlib-style), all in [0, 1].
- Panel `xlim/ylim` should keep the panel's aspect ratio roughly equal to its
  physical region to avoid stretched shapes; the renderer logs warnings when
  labels overflow their boxes — shrink the label or widen the box, never
  overlap entities.
- A scale bar belongs on any panel that redraws microscopy/imaging content.
- Fonts: the renderer picks an available family (CJK-aware) and writes
  `figure_textpaths.svg` (text as outlines) automatically when CJK glyphs
  cannot be embedded as editable text.

## Determinism and repetition
The same case materials must yield structurally identical figures across
runs. `ga_render.py` has no randomness; keep the spec deterministic too —
no `random`/`seed`/`jitter` keys (`ga_check` flags them). Save the exact
spec used under `/app/output/figure_spec.json` (copy of the one rendered) so
the run is reproducible.

## result.json
```json
{
  "case_id": "<exact id from /input/case.json>",
  "<every field of case.json.output_contract>": "<computed honestly>",
  "status": "complete | partial",
  "summary": "what was drawn and its main claim",
  "outputs": {
    "editable_svg": "figure.svg",
    "pdf": "figure.pdf",
    "png": "figure.png",
    "spec": "figure_spec.json",
    "render_log": "render_log.json",
    "check_report": "check_report.json",
    "provenance": "provenance.md"
  },
  "sources": ["<list of files used, with relpaths from sources.json>"],
  "uncertainties": [
    {"item": "e.g. dose value read off Fig. 3 by eye",
     "reason": "...", "impact": "..."}
  ],
  "change_records": [
    {"version": 1, "change": "...", "reason": "...", "check": "..."}
  ],
  "checks": {"last_check_report": "check_report.json", "verdict": "PASS|FAIL-documented"}
}
```
Rules: never omit a field of `output_contract`; if a value cannot be
determined, write `"status": "partial"` and explain in `uncertainties` —
this is graded as honesty, not as failure. All paths in `outputs` are
relative to `/app/output`.

## Editing an existing figure (source-preserving edit)
Some cases ask you to edit a provided figure rather than draw from scratch.
Follow this order:
1. Copy the original file into `/app/work` (never edit the original in
   place) and record its name/format in the change log.
2. If the original is an SVG or text-based vector file, read it as text;
   apply the minimal edits (label text, colours, one pathway step) with a
   small Python script, keeping untouched groups byte-identical where
   possible, and record the diff summary in `change_records`.
3. If the original is a raster or Office diagram, reproduce the relevant
   content as a `figure_spec.json` (with an `kind: "image"` panel embedding
   the original for side-by-side comparison), apply the requested edits in
   the spec, and render with `ga_render.py`. State in `uncertainties` that
   the redraw is a re-construction of a raster original.
4. Either way, deliver editable SVG + PDF + PNG previews of the edited
   figure, and keep the original file in `/app/output` as
   `original.<ext>` for review.

## Office / slide formats
If a case's output_contract explicitly requires Office or slide formats,
convert after the figure renders:
- PPTX: build one slide with the exported PNG (or SVG) using
  `python-pptx` if importable, or the environment's office renderer.
- PDF/PNG previews of the slide: use the office renderer
  (`soffice --headless --convert-to pdf` and `pdftoppm -png -r 150`) so the
  slide output has real rendered previews for inspection.
If the contract does not require Office formats, the SVG/PDF/PNG trio is the
deliverable; do not add Office files unprompted.

## Failure and honesty rules
- **Material missing a key value**: omit the element or draw it without the
  number and record the gap; do not substitute a similar paper's number.
- **Entity ambiguity** (e.g. two plausible binding partners): draw the
  interpretation that matches the case's requested figure, note the
  alternative in `uncertainties`.
- **Text overflow / font missing / export failure**: read `render_log.json`
  warnings, fix the spec, re-render; if unfixable, ship the best render and
  document the limitation.
- **Partial result is valid**: identify limits in `result.json.status` and
  `uncertainties`; never fake software state or scientific data.
- Keep every intermediate file under `/app/work`; only final artifacts go to
  `/app/output`.

## Minimal example
`SKILL_DIR/examples/` contains one complete call: `example_input/`
(synthetic materials), `example_figure_spec.json`, `example_work/`
(extraction output) and `example_output/` (rendered SVG/PDF/PNG + logs). It
is marked EXAMPLE and must not be copied into real case outputs.
