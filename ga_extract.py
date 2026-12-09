#!/usr/bin/env python3
"""
ga_extract.py — extract evidence from case materials into sources.json.

Scans an input directory for scientific materials and produces:
  <workdir>/sources.json       manifest + per-file extraction summaries
  <workdir>/extracted/<name>   extracted text (per PDF page or per file)

PDF text extraction tries, in order:
  1. pdftotext (poppler, usually the preinstalled "pdf-text-tool")
  2. python `fitz` (PyMuPDF)
  3. python `pypdf` / `PyPDF2`
If a PDF has no text layer, page images are rendered (pdftoppm) so the
agent can inspect/OCR them; the OCR step itself is left to the agent.

Tabular data (CSV/TSV/XLSX) is summarized: columns, dtypes, n, min/max,
non-null counts and head rows, so charts are built from real values.

Usage:
  python3 ga_extract.py INPUT_DIR WORKDIR

Exit code 0 on success; missing optional tools are recorded, not fatal.
"""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys


def run(cmd, timeout=120):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")
    except FileNotFoundError:
        return None, "", "not installed"
    except subprocess.TimeoutExpired:
        return -2, "", "timeout"


def extract_pdf(path, out_text_dir, rel, record):
    base = os.path.splitext(os.path.basename(path))[0]
    txt_path = os.path.join(out_text_dir, base + ".txt")
    record["pages"] = 0
    # 1. pdftotext
    code, out, err = run(["pdftotext", "-layout", path, txt_path])
    if code == 0 and os.path.exists(txt_path):
        with open(txt_path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
        record["method"] = "pdftotext"
        record["chars"] = len(text)
        record["pages"] = len(re_findall_pagebreaks(text))
    elif code is None:
        record["method"] = None
    else:
        # 2. python libraries
        text = None
        for mod in ("fitz", "pypdf", "PyPDF2"):
            try:
                if mod == "fitz":
                    import fitz
                    doc = fitz.open(path)
                    text = "\n".join(f"\f--- page {i + 1} ---\n" + pg.get_text()
                                     for i, pg in enumerate(doc))
                    record["pages"] = doc.page_count
                    record["method"] = "pymupdf"
                else:
                    lib = __import__(mod)
                    reader = lib.PdfReader(path)
                    text = "\n".join(f"\f--- page {i + 1} ---\n" + (pg.extract_text() or "")
                                     for i, pg in enumerate(reader.pages))
                    record["pages"] = len(reader.pages)
                    record["method"] = mod
                if text and text.strip():
                    break
            except Exception:
                text = None
                continue
        if text:
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(text)
            record["chars"] = len(text)
        else:
            record["text_extractable"] = False
            record["note"] = ("no text layer and no Python PDF library available; "
                              "render pages and OCR them")
    record["text_path"] = txt_path if os.path.exists(txt_path) else None
    record["text_head"] = open(txt_path, encoding="utf-8", errors="replace").read(1200) \
        if os.path.exists(txt_path) else ""


def re_findall_pagebreaks(text):
    return [i for i, ch in enumerate(text) if ch == "\f"]


def extract_pdf_pages(path, out_dir, rel, record):
    if os.environ.get("GA_SKIP_IMAGES"):
        record["page_images"] = []
        record["page_render_note"] = "skipped (GA_SKIP_IMAGES set)"
        return
    base = os.path.splitext(os.path.basename(path))[0]
    page_dir = os.path.join(out_dir, base + "_pages")
    os.makedirs(page_dir, exist_ok=True)
    code, out, err = run(["pdftoppm", "-png", "-r", "150", path,
                          os.path.join(page_dir, "page")], timeout=300)
    if code == 0:
        record["page_images"] = [os.path.join(base + "_pages", f)
                                 for f in sorted(os.listdir(page_dir))]
    else:
        record["page_images"] = []
        record["page_render_note"] = f"pdftoppm unavailable ({err[:60]})"


def summarize_tabular(path, record):
    try:
        import pandas as pd
    except ImportError:
        pandas = False
    else:
        pandas = True
    if not pandas:
        # csv fallback
        try:
            with open(path, newline="", encoding="utf-8-sig") as f:
                rows = list(csv.reader(f))
            if not rows:
                record["rows"] = 0
                return
            header, body = rows[0], rows[1:]
            record["columns"] = header
            record["rows"] = len(body)
            record["head"] = body[:6]
        except Exception as e:
            record["tabular_error"] = str(e)
        return
    try:
        if path.lower().endswith((".xlsx", ".xls")):
            df = pd.read_excel(path)
        else:
            df = pd.read_csv(path, sep=None, engine="python")
    except Exception as e:
        record["tabular_error"] = str(e)
        return
    record["columns"] = [str(c) for c in df.columns]
    record["rows"] = int(len(df))
    summary = {}
    for c in df.columns:
        s = df[c]
        col = {"dtype": str(s.dtype), "non_null": int(s.count())}
        if s.dtype.kind in "biufc":
            col["min"] = float(s.min()) if s.notna().any() else None
            col["max"] = float(s.max()) if s.notna().any() else None
            col["mean"] = float(s.mean()) if s.notna().any() else None
        elif s.dtype.kind in "OS":
            col["unique"] = int(s.nunique())
            col["values_head"] = [str(v) for v in s.dropna().unique()[:10]]
        summary[str(c)] = col
    record["columns_detail"] = summary
    record["head"] = df.head(6).astype(str).values.tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input_dir")
    ap.add_argument("workdir")
    args = ap.parse_args()

    root = os.path.abspath(args.input_dir)
    work = os.path.abspath(args.workdir)
    os.makedirs(work, exist_ok=True)
    out_text_dir = os.path.join(work, "extracted")
    os.makedirs(out_text_dir, exist_ok=True)

    sources = {"files": {}, "data_files": {}, "notes": []}
    skip_dirs = {"__pycache__", ".git"}

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        for fn in sorted(filenames):
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, root).replace("\\", "/")
            lower = fn.lower()
            rec = {"path": path, "relpath": rel}
            try:
                if lower.endswith(".pdf"):
                    extract_pdf(path, out_text_dir, rel, rec)
                    if rec.get("pages", 0) == 0:
                        extract_pdf_pages(path, out_text_dir, rel, rec)
                    sources["files"][rel] = rec
                elif lower.endswith((".csv", ".tsv", ".xlsx", ".xls")):
                    summarize_tabular(path, rec)
                    sources["data_files"][rel] = rec
                elif lower.endswith((".txt", ".md", ".json", ".yaml", ".yml")):
                    try:
                        with open(path, "r", encoding="utf-8", errors="replace") as f:
                            content = f.read()
                    except Exception as e:
                        rec["read_error"] = str(e)
                        content = ""
                    rec["chars"] = len(content)
                    rec["head"] = content[:1200]
                    if lower.endswith(".json"):
                        try:
                            rec["json_shape"] = json.loads(content) if content.strip() else None
                        except Exception:
                            rec["json_shape"] = None
                    sources["files"][rel] = rec
                else:
                    sources["notes"].append(f"skipped non-text file: {rel}")
            except Exception as e:
                rec["error"] = str(e)
                sources["files"][rel] = rec

    sources["root"] = root
    sources["generated_by"] = "ga_extract.py 1.0.0"
    out = os.path.join(work, "sources.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(sources, f, ensure_ascii=False, indent=2)
    print(json.dumps({"files": len(sources["files"]),
                      "data_files": len(sources["data_files"]),
                      "notes": sources["notes"][:10],
                      "manifest": out}, ensure_ascii=False, indent=2))
    sys.exit(0)


if __name__ == "__main__":
    main()
