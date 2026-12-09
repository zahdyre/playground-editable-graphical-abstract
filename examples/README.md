# Example — minimal call demonstration (EXAMPLE, not a test answer)

This directory demonstrates the skill's full interface on **synthetic**
materials. Nothing here is a real study or a formal case answer.

- `example_input/` — synthetic materials (a study summary and one CSV).
- `example_figure_spec.json` — the declarative figure spec.
- `example_work/` — extraction output (`sources.json`, extracted text).
- `example_output/` — rendered deliverables: `figure.svg` (layered editable
  SVG), `figure.pdf`, `figure.png`, `render_log.json`, `check_report.json`.

Reproduce with:

```bash
python3 ga_extract.py examples/example_input examples/example_work
python3 ga_render.py examples/example_figure_spec.json examples/example_output
python3 ga_check.py examples/example_figure_spec.json examples/example_output examples/example_work/sources.json
```

The check report ends with `"verdict": "PASS"` (8/8 checks).
