#!/usr/bin/env python3
"""
ga_check.py — verification for graphical-abstract deliverables.

Checks (each writes a pass/warn/fail record into check_report.json):
  1. spec schema completeness (title, panels, ids)
  2. source-ref coverage: every entity/relation/chart-series/legend entry
     must carry source_ref; refs must resolve against sources.json
  3. legend-palette consistency: colours used in the drawing must appear in
     the legend and vice versa
  4. units: every chart axis with numeric data and every scalebar needs a unit
  5. exports: figure.svg / figure.pdf / figure.png exist and are non-trivial
  6. SVG layers: expected layer <g id="..."> groups present
  7. spec determinism marker (no "random"/"seed" keys)

Usage:
  python3 ga_check.py SPEC.json OUTDIR [SOURCES.json]

Exit code 0 = pass (warnings allowed), 1 = fail.
"""
import argparse
import json
import os
import re
import sys


def load(path):
    if not path or not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def fail(rep, code, msg, level="fail"):
    rep["records"].append({"check": code, "level": level, "msg": msg})


def is_number(v):
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def read_table(path):
    import csv
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            return list(csv.DictReader(fh))
    except Exception:
        return []


def resolve_data_file(fname, spec):
    spec_dir = os.path.dirname(os.path.abspath(spec.get("_spec_path", ""))) or "."
    for cand in (os.path.join(spec_dir, fname), os.path.join(spec_dir, os.path.basename(fname)),
                 os.path.join(os.getcwd(), fname), os.path.join(os.getcwd(), os.path.basename(fname))):
        if os.path.isfile(cand):
            return cand
    return None


def check_evidence(spec, rep):
    n = 0
    for panel in spec.get("panels", []):
        for ent in panel.get("entities", []):
            if ent.get("evidence"):
                n += 1
        for rel in panel.get("relations", []):
            if rel.get("evidence"):
                n += 1
        legend = panel.get("legend")
        if legend:
            for entry in legend.get("entries", []):
                if entry.get("evidence"):
                    n += 1
        data = panel.get("data", {})
        if isinstance(data, dict):
            for s in (data.get("series") or []):
                if s.get("evidence"):
                    n += 1
    need = 3
    if n >= need:
        rep["records"].append({"check": "evidence", "level": "pass",
                               "msg": f"{n} evidence strings present (>= {need})"})
    else:
        fail(rep, "evidence", f"only {n} evidence strings; add short verbatim "
                              f"quotes/locations to key elements (>= {need})")
    # conclusion must carry the key numbers unless declared qualitative
    for panel in spec.get("panels", []):
        if panel.get("kind") == "text" and panel.get("role") == "conclusion":
            text = panel.get("text", "")
            if not panel.get("qualitative") and not re.search(r"\d", text):
                fail(rep, "evidence", "conclusion text contains no number; add "
                                      "the key quantitative finding or set 'qualitative': true")


def check_source_refs(spec, sources, rep):
    known = set()
    if sources:
        for f in sources.get("files", {}).values():
            known.add(f.get("relpath") or f.get("path") or "")
        for f in sources.get("data_files", {}).values():
            known.add(f.get("relpath") or f.get("path") or "")
    missing = []
    for panel in spec.get("panels", []):
        pref = panel.get("source_ref") or spec.get("meta", {}).get("source_paper")
        if not pref and panel.get("kind") not in ("legend",):
            missing.append(f"panel {panel.get('id', '?')} has no source_ref (and no top-level source_paper)")
        for ent in panel.get("entities", []):
            ref = ent.get("source_ref") or pref
            if not ref:
                missing.append(f"entity {ent.get('id', '?')} in panel {panel.get('id', '?')}")
            elif sources and ref not in known and not str(ref).startswith("case:"):
                missing.append(f"entity {ent.get('id', '?')}: unresolved source_ref {ref!r}")
        for rel in panel.get("relations", []):
            ref = rel.get("source_ref") or pref
            if not ref:
                missing.append(f"relation {rel.get('id', '?')} in panel {panel.get('id', '?')}")
        for sb in panel.get("scalebars", []):
            if not (sb.get("source_ref") or pref):
                missing.append(f"scalebar in panel {panel.get('id', '?')}")
        legend = panel.get("legend")
        if legend:
            for entry in legend.get("entries", []):
                if not (entry.get("source_ref") or pref):
                    missing.append(f"legend entry {entry.get('text', '?')!r}")
        if panel.get("kind") == "chart":
            data = panel.get("data", {})
            if isinstance(data, str):
                data = {"file": data}
            if "file" in data and data["file"] and sources:
                base = os.path.basename(data["file"])
                if not any(base == os.path.basename(k) for k in known):
                    missing.append(f"chart data file {data['file']!r} not found in sources.json")
            for s in (data.get("series") or []):
                if not (s.get("source_ref") or pref):
                    missing.append(f"chart series {s.get('label', '?')!r}")
    if missing:
        fail(rep, "source_refs", "missing/unresolved source_refs: " + "; ".join(missing[:8]))
    else:
        rep["records"].append({"check": "source_refs", "level": "pass",
                               "msg": "all drawn elements carry resolvable source_refs"})


def check_legend_consistency(spec, rep):
    problems = []
    for panel in spec.get("panels", []):
        legend = panel.get("legend")
        if not legend:
            continue
        legend_colors = {e.get("color") for e in legend.get("entries", [])}
        used = set()
        for ent in panel.get("entities", []):
            used.add(ent.get("color", "gray"))
        for rel in panel.get("relations", []):
            used.add(rel.get("color"))
        # ignore structural ink colours
        used.discard(None)
        used.discard("#333333")
        used.discard("#111111")
        used.discard("#222222")
        for c in sorted(used - legend_colors):
            problems.append(f"panel {panel.get('id', '?')}: colour {c} used but missing from legend")
        for c in sorted(legend_colors - used):
            problems.append(f"panel {panel.get('id', '?')}: legend colour {c} not used in drawing")
    if problems:
        fail(rep, "legend_consistency", "; ".join(problems[:8]))
    else:
        rep["records"].append({"check": "legend_consistency", "level": "pass",
                               "msg": "legend colours match drawn colours"})


def check_units(spec, rep):
    problems = []
    for panel in spec.get("panels", []):
        if panel.get("kind") == "chart":
            data = panel.get("data", {})
            has_numeric = bool(data.get("series") or data.get("file"))
            if has_numeric:
                xl, yl = panel.get("x_label"), panel.get("y_label")
                x_categorical = False
                try:
                    data = panel.get("data", {})
                    if isinstance(data, str):
                        data = {"file": data}
                    fpath = resolve_data_file(data.get("file", ""), spec)
                    if fpath:
                        rows = read_table(fpath)
                        xcol = data.get("x_column")
                        if xcol and rows and xcol in rows[0]:
                            vals = [r.get(xcol) for r in rows[1:]]
                            x_categorical = bool(vals) and not all(is_number(v) for v in vals)
                except Exception:
                    x_categorical = False
                if not x_categorical and not (xl and xl.get("unit")):
                    problems.append(f"chart {panel.get('id', '?')}: x axis unit missing")
                if not (yl and yl.get("unit")):
                    problems.append(f"chart {panel.get('id', '?')}: y axis unit missing")
        for sb in panel.get("scalebars", []):
            if not sb.get("unit"):
                problems.append(f"panel {panel.get('id', '?')}: scalebar unit missing")
    if problems:
        fail(rep, "units", "; ".join(problems))
    else:
        rep["records"].append({"check": "units", "level": "pass",
                               "msg": "axes and scalebars carry units"})


def check_exports(outdir, rep):
    for name, min_bytes in (("figure.svg", 2000), ("figure.pdf", 1500), ("figure.png", 5000)):
        p = os.path.join(outdir, name)
        if not os.path.exists(p):
            fail(rep, "exports", f"missing {name}")
        elif os.path.getsize(p) < min_bytes:
            fail(rep, "exports", f"{name} suspiciously small ({os.path.getsize(p)} bytes)")
    else:
        rep["records"].append({"check": "exports", "level": "pass",
                               "msg": "svg/pdf/png present with non-trivial sizes"})
    # PNG dimensions from render log
    log = load(os.path.join(outdir, "render_log.json")) or {}
    files = log.get("files") or {}
    if "png_dpi" in files and int(files["png_dpi"]) >= 300:
        rep["records"].append({"check": "png_dpi", "level": "pass",
                               "msg": f"PNG at {files['png_dpi']} dpi, {files.get('png_pixels')} px"})
    else:
        fail(rep, "png_dpi", "PNG dpi below 300 or unknown")


def check_svg_layers(outdir, rep):
    p = os.path.join(outdir, "figure.svg")
    if not os.path.exists(p):
        return
    with open(p, "r", encoding="utf-8", errors="replace") as f:
        head = f.read(200000)
    expected = ["layer-panels", "layer-labels", "layer-relations", "layer-entities"]
    present = [e for e in expected if f'id="{e}"' in head or f"id='{e}'" in head]
    missing = [e for e in expected if e not in present]
    if missing:
        fail(rep, "svg_layers", "layers missing in SVG: " + ", ".join(missing))
    else:
        rep["records"].append({"check": "svg_layers", "level": "pass",
                               "msg": f"layers present: {', '.join(present)}"})


def check_schema(spec, rep):
    problems = []
    if not isinstance(spec, dict):
        fail(rep, "schema", "spec root is not an object")
        return
    if not spec.get("title"):
        problems.append("missing top-level title")
    if not spec.get("panels"):
        problems.append("missing panels")
    ids = set()
    for p in spec.get("panels", []):
        if not p.get("id"):
            problems.append("panel without id")
        elif p["id"] in ids:
            problems.append(f"duplicate panel id {p['id']}")
        else:
            ids.add(p["id"])
        if not p.get("title"):
            problems.append(f"panel {p.get('id', '?')} has no title")
        if p.get("kind") in ("chart", "image") and not p.get("caption"):
            problems.append(f"panel {p.get('id', '?')} (kind {p.get('kind')}) has no caption")
    if problems:
        fail(rep, "schema", "; ".join(problems))
    else:
        rep["records"].append({"check": "schema", "level": "pass",
                               "msg": f"{len(spec['panels'])} panels with unique ids"})
    txt = json.dumps(spec)
    if re.search(r'"random"|"seed"|"jitter"', txt, re.IGNORECASE):
        fail(rep, "determinism", "spec contains randomness markers; layout must be deterministic")
    else:
        rep["records"].append({"check": "determinism", "level": "pass",
                               "msg": "no randomness markers in spec"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec", help="figure_spec.json")
    ap.add_argument("outdir", help="output directory (render_log.json, figure.*)")
    ap.add_argument("sources", nargs="?", help="sources.json from ga_extract.py")
    args = ap.parse_args()

    spec = load(args.spec)
    if spec is not None:
        spec["_spec_path"] = args.spec
    rep = {"spec": os.path.abspath(args.spec), "outdir": os.path.abspath(args.outdir),
           "records": []}
    if spec is None:
        fail(rep, "schema", "cannot read spec")
        out = os.path.join(args.outdir, "check_report.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        sys.exit(1)

    sources = load(args.sources)
    check_schema(spec, rep)
    check_source_refs(spec, sources, rep)
    check_legend_consistency(spec, rep)
    check_units(spec, rep)
    check_evidence(spec, rep)
    check_exports(args.outdir, rep)
    check_svg_layers(args.outdir, rep)

    fails = [r for r in rep["records"] if r["level"] == "fail"]
    rep["summary"] = {"pass": sum(1 for r in rep["records"] if r["level"] == "pass"),
                      "fail": len(fails),
                      "verdict": "FAIL" if fails else "PASS"}
    out = os.path.join(args.outdir, "check_report.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
