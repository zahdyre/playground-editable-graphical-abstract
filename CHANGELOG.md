# Changelog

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
