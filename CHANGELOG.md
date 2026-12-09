# Changelog

## 1.2.0 — 2026-12-09
- Evidence-depth check in ga_check: at least 3 verbatim evidence strings across
  the spec; conclusion text must carry the key quantitative finding (or set
  `"qualitative": true`).
- SKILL.md: captions on panels, evidence fields in the copy-paste template,
  conclusion-numbers rule.

## 1.1.0 — 2026-12-09
- `layout: "auto"`: panels auto-placed by role (question/method/result/... grid
  plus conclusion strip) and entities auto-arranged in chains; no coordinates
  required in specs.
- Relations trimmed to entity edges so arrows never cross boxes.
- `source_ref` inheritance from panel to its children (renderer + checker).
- Chart x-axis unit optional when the x column is categorical.
- Text panel offsets computed in pixels (robust to short conclusion strips).
- Larger legend spacing and left-aligned legend text (no symbol/text overlap).
- `GA_SKIP_IMAGES=1` fast path in ga_extract for tight time budgets.
- SKILL.md: mandatory early result.json skeleton, single-line frontmatter
  description, copy-paste minimal template, 300 s time guard.
- requirements.txt added; example PDF/PNG are runtime-generated and no longer
  bundled (binary files are not valid Skill resources).

## 1.0.0 — initial version
- Declarative figure_spec.json -> ga_render (SVG/PDF/PNG with named layers)
  -> ga_check (8 checks) -> result.json; ga_extract for sources.json.
- Example pipeline on synthetic materials, 8/8 checks passing.

## 1.0.0 — 2026-12-09
- Initial release.
- `ga_extract.py`: PDF text extraction (pdftotext / PyMuPDF / pypdf fallbacks),
  page rendering for scan-only PDFs, tabular summaries (CSV/TSV/XLSX).
- `ga_render.py`: deterministic spec-to-figure renderer; panel kinds
  schematic/flowchart/mechanism/chart/image/text/legend; named SVG layers;
  Okabe-Ito-style colour-blind-safe palette by key; CJK font detection with
  text-as-outlines SVG variant; auto label wrap/shrink; scale bars; SVG+PDF+PNG
  (300 dpi) exports; render_log.json.
- `ga_check.py`: schema, source-ref coverage, legend-palette consistency,
  units, exports, SVG layers, determinism checks; check_report.json.
- `SKILL.md`: runtime contract workflow with request/time budget guidance,
  result.json assembly rules (echo all output_contract fields + case_id),
  honesty and failure rules.
- `examples/`: minimal call example (synthetic materials), fully marked
  EXAMPLE.
