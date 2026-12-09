# Editable Graphical Abstract Skill — README

A deterministic, source-auditable pipeline that turns scientific materials
(papers, data tables, experimental notes) into a **single-page graphical
abstract**: editable layered SVG + embedded-font PDF + 300-dpi PNG, with a
per-element source map, units, legends and export checks.

## What is in this submission

| File | Role |
|------|------|
| `SKILL.md` | Agent-facing skill: workflow, spec schema, honesty rules (frontmatter: name/description). |
| `ga_extract.py` | Scans the case's input directory; extracts PDF text (pdftotext/PyMuPDF/pypdf), renders pages when there is no text layer, summarizes CSV/XLSX/TSV; writes `sources.json`. |
| `ga_render.py` | Deterministic renderer: `figure_spec.json` -> `figure.svg` (layered, editable text), `figure.pdf` (embedded fonts), `figure.png` (300 dpi), `render_log.json`. |
| `ga_check.py` | Verifier: schema, source-ref coverage, legend-palette consistency, units, exports, SVG layers, determinism; writes `check_report.json`. |
| `examples/` | Minimal call example (input, spec, rendered output), all marked EXAMPLE. |
| `CHANGELOG.md` | Version history. |

## Dependencies

- Python 3.8+ with **matplotlib** (the only hard runtime dependency; the
  evaluation environment's `scientific-python` tool provides it).
- Optional, auto-detected with graceful fallbacks: `pdftotext`/`pdftoppm`
  (pdf-text/pdf-render tools), PyMuPDF or pypdf, pandas, Pillow, and any CJK
  font for non-Latin labels.
- No network access is needed at runtime.

## Usage (for a human or an agent)

```bash
# 1. Extract evidence from the case materials
python3 ga_extract.py /path/to/case/input /path/to/work
# 2. Author figure_spec.json (schema: SKILL.md, section "figure_spec.json schema")
# 3. Render
python3 ga_render.py /path/to/work/figure_spec.json /path/to/output
# 4. Verify
python3 ga_check.py /path/to/work/figure_spec.json /path/to/output /path/to/work/sources.json
# 5. Fix spec and repeat 3-4 until check_report.json has no "fail" records
```

## Why this pipeline

- **Auditable**: every drawn element carries `source_ref` + `evidence`; the
  spec is a JSON record of what was drawn and why; `provenance.md` is
  generated alongside for humans.
- **Reproducible**: the renderer is deterministic; the same spec always
  yields the same layout, so repeated runs can be diffed.
- **Editable**: the SVG keeps text as text and groups elements into named
  layers (`layer-entities`, `layer-relations`, `layer-labels`,
  `layer-legends`, `layer-scalebars`, `layer-titles`, `layer-panels`).
- **Colour-safe**: a fixed Okabe-Ito-style palette is used by name; the
  checker enforces that the legend covers every semantic colour.
- **Honest**: missing values, ambiguity and check failures are recorded,
  never silently papered over.

## Known limits

- Hand-authored schematics are drawn as boxes/arrows, not molecular
  structures; for a chemical structure, embed the original image with
  `kind: "image"` and redraw the pathway around it.
- Text fit is estimated with the matplotlib renderer; very long labels are
  wrapped and shrunk, and the render log records warnings. If a label still
  overflows, shorten it in the spec — content edits stay in the spec, not in
  the exported files.
- CJK labels: if no CJK font is installed, `figure.svg` keeps editable text
  (viewer-dependent glyphs) and a `figure_textpaths.svg` variant with text as
  outlines is written automatically; PDF/PNG remain correct.
- The example under `examples/` uses synthetic materials; it demonstrates
  the interface only and is not a test answer.
