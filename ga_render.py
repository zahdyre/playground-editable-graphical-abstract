#!/usr/bin/env python3
"""
ga_render.py — deterministic single-page graphical-abstract renderer.

Input : figure_spec.json (schema documented in SKILL.md)
Output: figure.svg (layered, editable text), figure.pdf (embedded fonts),
        figure.png (300 dpi), render_log.json

One figure, three exports, no randomness: the same spec always produces the
same layout. Panels are placed by explicit region coordinates in reading
order (question -> method -> result -> conclusion).

Layer ids (SVG <g id="...">) follow a fixed scheme so every element can be
located and edited in Inkscape/Illustrator:
  layer-canvas  layer-panels  layer-entities  layer-relations
  layer-labels  layer-legends  layer-scalebars  layer-titles

Usage:
  python3 ga_render.py SPEC.json OUTDIR [--dpi 300] [--seed-cjk]
"""
import argparse
import json
import math
import os
import re
import sys
import unicodedata

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import (Circle, Ellipse, FancyArrowPatch, FancyBboxPatch,
                                Polygon, Rectangle)
from matplotlib.text import Text

SKILL_VERSION = "1.0.0"

# Colour-vision-safe palette (Okabe-Ito derived); luminance for grayscale checks.
PALETTE = {
    "blue":    {"hex": "#0072B2", "lum": 0.52},
    "orange":  {"hex": "#E69F00", "lum": 0.54},
    "green":   {"hex": "#009E73", "lum": 0.53},
    "red":     {"hex": "#D55E00", "lum": 0.46},
    "purple":  {"hex": "#CC79A7", "lum": 0.46},
    "cyan":    {"hex": "#56B4E9", "lum": 0.62},
    "yellow":  {"hex": "#F0E442", "lum": 0.85},
    "gray":    {"hex": "#999999", "lum": 0.55},
    "black":   {"hex": "#111111", "lum": 0.06},
    "white":   {"hex": "#FFFFFF", "lum": 0.99},
}

DEFAULT_FONTS = ["DejaVu Sans", "Liberation Sans", "Arial", "Helvetica"]
CJK_CANDIDATES = [
    "Noto Sans CJK SC", "Noto Sans CJK", "Source Han Sans SC", "Source Han Sans CN",
    "Microsoft YaHei", "SimHei", "WenQuanYi Zen Hei", "WenQuanYi Micro Hei",
    "PingFang SC", "Hiragino Sans GB", "AR PL UMing CN", "Droid Sans Fallback",
]


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def has_cjk(s):
    if not isinstance(s, str):
        return False
    return any(
        "\u3400" <= ch <= "\u9fff" or "\uf900" <= ch <= "\ufaff"
        or "\u3040" <= ch <= "\u30ff" or "\uac00" <= ch <= "\ud7af"
        for ch in s
    )


def find_font(prefer_cjk=False):
    """Return an available font family name for the current figure text."""
    available = {f.name for f in fm.fontManager.ttflist}
    if prefer_cjk:
        for name in CJK_CANDIDATES:
            if name in available:
                return name
        # fall back to any font whose name suggests CJK
        for f in fm.fontManager.ttflist:
            if any(tok in f.name for tok in ("CJK", "YaHei", "SimHei", "WenQuanYi", "PingFang")):
                return f.name
    for name in DEFAULT_FONTS:
        if name in available:
            return name
    return matplotlib.rcParams["font.family"][0] if matplotlib.rcParams["font.family"] else "DejaVu Sans"


def color_of(key, overrides=None):
    overrides = overrides or {}
    if key in overrides:
        return overrides[key]
    if key in PALETTE:
        return PALETTE[key]["hex"]
    return key if re.match(r"^#[0-9a-fA-F]{6}$", str(key)) else PALETTE["gray"]["hex"]


# --------------------------------------------------------------------------
# text fitting
# --------------------------------------------------------------------------

def wrap_label(ax, renderer, text, fontsize, max_w_data):
    """Wrap `text` so each line fits max_w_data in data units. Returns lines."""
    if not text:
        return [""]
    words = text.split()
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        t = ax.text(0, 0, cand, fontsize=fontsize, family=ax.figure._cjk_font)
        bb = t.get_window_extent(renderer)
        t.remove()
        w_data = bb.width * (ax.get_xlim()[1] - ax.get_xlim()[0]) / max(ax.bbox.width, 1)
        if w_data <= max_w_data or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


CURRENT_LOG = []


def warn(msg):
    CURRENT_LOG.append({"level": "warning", "msg": msg})


def draw_centered_text(ax, renderer, x, y, text, fontsize, color, gid, max_w=None,
                       weight="normal", ha="center", va="center", shrink=True,
                       max_h=None, ctx=""):
    """Text at (x,y) data coords; wraps/shrinks to fit max_w if given."""
    lines = wrap_label(ax, renderer, text, fontsize, max_w) if max_w else [text]
    if shrink and len(lines) > 1:
        fontsize = max(fontsize * 0.9, 5.5)
        lines = wrap_label(ax, renderer, text, fontsize, max_w) if max_w else lines
    disp = []
    yspan = ax.get_ylim()[1] - ax.get_ylim()[0]
    xspan = ax.get_xlim()[1] - ax.get_xlim()[0]
    dy = fontsize * 1.45 * (ax.figure.dpi / 72.0) * (yspan / max(ax.bbox.height, 1))
    y0 = y + (len(lines) - 1) * dy / 2
    for i, line in enumerate(lines):
        t = ax.text(x, y0 - i * dy, line, fontsize=fontsize, color=color,
                    ha=ha, va=va, weight=weight,
                    family=ax.figure._cjk_font, zorder=5)
        if gid:
            t.set_gid(gid)
        disp.append(t)
    # overflow check (after drawing, extents are reliable)
    if max_w or max_h:
        for line in disp:
            bb = line.get_window_extent(renderer)
            w_data = bb.width * (xspan / max(ax.bbox.width, 1))
            if max_w and w_data > max_w * 1.12:
                warn(f"label overflow (width {w_data:.0f} > {max_w:.0f}): "
                     f"{text!r} {ctx}")
                break
        block_h = dy * len(lines)
        if max_h and block_h > max_h * 1.2:
            warn(f"label overflow (height {block_h:.0f} > {max_h:.0f}): "
                 f"{text!r} {ctx}")
    return disp


def draw_node(ax, spec, renderer, log):
    """Draw one schematic entity. Shapes: rect, rounded, ellipse, circle,
    hexagon, pill, chevron, parallelogram, node (bare label)."""
    x, y = spec.get("x", 50), spec.get("y", 50)
    w = spec.get("w", 120)
    h = spec.get("h", 60)
    shape = spec.get("shape", "rounded")
    fill = color_of(spec.get("color", "gray"), spec.get("palette_override"))
    edge = spec.get("edge", "#111111")
    lw = spec.get("linewidth", 1.4)
    gid = "layer-entities"
    patch = None
    if shape == "rect":
        patch = Rectangle((x - w / 2, y - h / 2), w, h, facecolor=fill,
                          edgecolor=edge, linewidth=lw)
    elif shape == "rounded":
        patch = FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                               boxstyle=f"round,pad=0.02,rounding_size={min(w, h) * 0.18}",
                               facecolor=fill, edgecolor=edge, linewidth=lw)
    elif shape == "ellipse":
        patch = Ellipse((x, y), w, h, facecolor=fill, edgecolor=edge, linewidth=lw)
    elif shape == "circle":
        d = max(w, h)
        patch = Circle((x, y), d / 2, facecolor=fill, edgecolor=edge, linewidth=lw)
    elif shape == "hexagon":
        pts = [(x + d * math.cos(math.pi / 3 * (i * 2 + 1)), y + d * math.sin(math.pi / 3 * (i * 2 + 1)))
               for i, d in enumerate((w / 2, w / 2, w / 2, w / 2, w / 2, w / 2))]
        # simpler regular hexagon built from width
        rx, ry = w / 2, h / 2
        ang = [math.pi / 2 + k * math.pi / 3 for k in range(6)]
        pts = [(x + rx * math.cos(a), y + ry * math.sin(a)) for a in ang]
        patch = Polygon(pts, closed=True, facecolor=fill, edgecolor=edge, linewidth=lw)
    elif shape == "pill":
        patch = FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                               boxstyle=f"round,pad=0.02,rounding_size={h / 2}",
                               facecolor=fill, edgecolor=edge, linewidth=lw)
    elif shape == "chevron":
        pts = [(x - w / 2, y - h / 2), (x + w / 2 - h / 3, y - h / 2),
               (x + w / 2, y), (x + w / 2 - h / 3, y + h / 2),
               (x - w / 2, y + h / 2)]
        patch = Polygon(pts, closed=True, facecolor=fill, edgecolor=edge, linewidth=lw)
    elif shape == "parallelogram":
        pts = [(x - w / 2 + h / 4, y - h / 2), (x + w / 2 + h / 4, y - h / 2),
               (x + w / 2 - h / 4, y + h / 2), (x - w / 2 - h / 4, y + h / 2)]
        patch = Polygon(pts, closed=True, facecolor=fill, edgecolor=edge, linewidth=lw)
    elif shape in ("node", "none"):
        patch = None
    else:
        patch = Rectangle((x - w / 2, y - h / 2), w, h, facecolor=fill,
                          edgecolor=edge, linewidth=lw, linestyle="--")
        log.append({"level": "warning", "msg": f"unknown shape '{shape}', used dashed rect"})
    if patch is not None:
        patch.set_gid(gid)
        patch.set_zorder(3)
        ax.add_patch(patch)
    # label inside/under
    label = spec.get("label", "")
    if label:
        fs = spec.get("fontsize", 9)
        if shape in ("node", "none"):
            draw_centered_text(ax, renderer, x, y, label, fs, "#111111",
                               "layer-labels", max_w=w * 1.4, shrink=True,
                               ctx=f"(entity {spec.get('id', '?')})")
        else:
            draw_centered_text(ax, renderer, x, y, label, fs, spec.get("text_color", "#111111"),
                               "layer-labels", max_w=w * 0.86, shrink=True,
                               max_h=h * 0.85, ctx=f"(entity {spec.get('id', '?')})")
    if spec.get("evidence") and spec.get("show_evidence"):
        ev = spec["evidence"]
        t = ax.text(x + w / 2 + 3, y + h / 2 - 2, ev, fontsize=5.5, color="#555555",
                    ha="left", va="top", family=ax.figure._cjk_font, zorder=6)
        t.set_gid("layer-labels")
    return patch


def draw_relation(ax, spec, entities, renderer, log):
    a = entities.get(spec.get("from"))
    b = entities.get(spec.get("to"))
    if a is None or b is None:
        log.append({"level": "error",
                    "msg": f"relation {spec.get('id', '?')}: unknown endpoint "
                           f"{spec.get('from')!r} -> {spec.get('to')!r}"})
        return None
    axp = (a.get("x", 0), a.get("y", 0))
    bxy = (b.get("x", 0), b.get("y", 0))
    # trim arrow to box edges when geometry is known, so lines never cross boxes
    def edge_point(cx, cy, w, h, tx, ty):
        dx, dy = tx - cx, ty - cy
        n = math.hypot(dx, dy)
        if n < 1e-6:
            return (cx, cy)
        ux, uy = dx / n, dy / n
        k = min((w / 2) / max(abs(ux), 1e-9), (h / 2) / max(abs(uy), 1e-9))
        return (cx + ux * k, cy + uy * k)
    if "w" in a and "h" in a and "w" in b and "h" in b:
        start = edge_point(axp[0], axp[1], a["w"], a["h"], bxy[0], bxy[1])
        end = edge_point(bxy[0], bxy[1], b["w"], b["h"], axp[0], axp[1])
        axp, bxy = start, end
    style = spec.get("style", "arrow")
    color = color_of(spec.get("color", "#333333"), spec.get("palette_override"))
    if style == "dashed":
        ls, arr = "--", "-|>"
    elif style == "line":
        ls, arr = "-", "-"
    elif style == "double":
        ls, arr = "-", "<|-|>"
    else:
        ls, arr = "-", "-|>"
    rad = float(spec.get("arc", 0.0))
    ar = FancyArrowPatch(axp, bxy, arrowstyle=arr, connectionstyle=f"arc3,rad={rad}",
                         color=color, linewidth=spec.get("linewidth", 1.6),
                         linestyle=ls, mutation_scale=spec.get("arrow_size", 13),
                         shrinkA=spec.get("shrink", 5), shrinkB=spec.get("shrink", 5),
                         transform=ax.transData, zorder=4)
    ar.set_figure(ax.figure)
    ar.set_gid("layer-relations")
    ax.add_patch(ar)
    label = spec.get("label", "")
    if label:
        mx, my = (axp[0] + bxy[0]) / 2, (axp[1] + bxy[1]) / 2
        # offset label perpendicular to direction
        dx, dy = bxy[0] - axp[0], bxy[1] - axp[1]
        n = math.hypot(dx, dy) or 1
        px, py = -dy / n, dx / n
        off = spec.get("label_offset", 18)
        draw_centered_text(ax, renderer, mx + px * off, my + py * off, label,
                           spec.get("fontsize", 7.5), "#222222", "layer-labels",
                           max_w=180, shrink=True)
    return ar


def draw_scalebar(ax, spec, log):
    x, y = spec.get("x", 50), spec.get("y", 30)
    length = spec.get("length", 100)
    height = spec.get("height", 8)
    ax.plot([x, x + length], [y, y], color="#111111", linewidth=2, solid_capstyle="butt",
            zorder=6, gid="layer-scalebars")
    ax.plot([x, x], [y - height, y + height], color="#111111", linewidth=2, zorder=6,
            gid="layer-scalebars")
    ax.plot([x + length, x + length], [y - height, y + height], color="#111111",
            linewidth=2, zorder=6, gid="layer-scalebars")
    label = spec.get("label") or f"{spec.get('value', length)} {spec.get('unit', '')}".strip()
    t = ax.text(x + length / 2, y - height * 2.2, label, fontsize=8, ha="center",
                family=ax.figure._cjk_font, zorder=6)
    t.set_gid("layer-labels")


def resolve_file(path, spec_dir):
    """Resolve a relative data/image path: spec dir first, then runtime roots."""
    if not path:
        return None
    if os.path.isabs(path):
        return path if os.path.exists(path) else None
    candidates = [os.path.join(spec_dir, path)]
    base = os.path.basename(path)
    for root in ("/input", "/app/work", spec_dir):
        candidates.append(os.path.join(root, path))
        if base != path:
            candidates.append(os.path.join(root, base))
    for c in candidates:
        if os.path.exists(c):
            return os.path.abspath(c)
    return os.path.abspath(candidates[0])


def draw_chart(ax, spec, renderer, log, spec_dir):
    """Bar/line/scatter/box charts on real axes with units and legend."""
    data = spec.get("data", {})
    if "file" in data and data["file"]:
        path = resolve_file(data["file"], spec_dir)
        if not os.path.exists(path):
            log.append({"level": "error", "msg": f"chart data file missing: {path}"})
            return
        try:
            import pandas as pd
            df = pd.read_csv(path)
        except Exception:
            import csv
            with open(path, newline="", encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            df = rows
        xcol = data.get("x_column", "x")
        records = df if isinstance(df, list) else df.to_dict("records")
        x = [r[xcol] for r in records]
        errcol = data.get("errors_column")
        series = []
        for ycol in data.get("y_columns", ["y"]):
            s = {
                "label": ycol,
                "values": [r[ycol] for r in records],
                "color": spec.get("color", "blue"),
                "source_ref": spec.get("source_ref", "?"),
            }
            if errcol and errcol in (records[0] if records else {}):
                s["errors"] = [r[errcol] for r in records]
            series.append(s)
        inline = False
    else:
        inline = True
        x = data.get("x", [])
        series = data.get("series", [])
        if isinstance(series, dict):  # single series shorthand
            series = [series]

    kind = spec.get("type", "bar")
    n = len(x)
    if n == 0:
        log.append({"level": "error", "msg": f"chart {spec.get('id')}: empty data"})
        return

    # numeric x? use indices otherwise
    xnum, xticks = [], []
    for i, v in enumerate(x):
        try:
            xnum.append(float(v))
            xticks.append(str(v))
        except (TypeError, ValueError):
            xnum.append(i)
            xticks.append(str(v))

    colors_used = set()
    if kind == "bar":
        nser = len(series)
        width = spec.get("bar_width", 0.8 / max(nser, 1))
        for si, s in enumerate(series):
            c = color_of(s.get("color", spec.get("color", "blue")), spec.get("palette_override"))
            colors_used.add(c)
            vals = [float(v) for v in s.get("values", [])]
            errs = s.get("errors")
            offset = (si - (nser - 1) / 2) * width
            ax.bar([v + offset for v in xnum], vals, width=width, color=c,
                   label=s.get("label", f"series{si}"),
                   yerr=errs if errs else None, capsize=3 if errs else 0,
                   edgecolor="#111111", linewidth=0.5, zorder=3)
        ax.set_xticks(xnum)
        ax.set_xticklabels(xticks, rotation=spec.get("xtick_rotation", 0))
    elif kind == "line":
        for si, s in enumerate(series):
            c = color_of(s.get("color", spec.get("color", "blue")), spec.get("palette_override"))
            colors_used.add(c)
            vals = [float(v) for v in s.get("values", [])]
            ax.plot(xnum, vals, color=c, marker=s.get("marker", "o"),
                    markersize=s.get("markersize", 3.5),
                    label=s.get("label", f"series{si}"), linewidth=1.8, zorder=3)
        ax.set_xticks(xnum)
        ax.set_xticklabels(xticks, rotation=spec.get("xtick_rotation", 0))
    elif kind == "scatter":
        for si, s in enumerate(series):
            c = color_of(s.get("color", spec.get("color", "blue")), spec.get("palette_override"))
            colors_used.add(c)
            vals = [float(v) for v in s.get("values", [])]
            ax.scatter(xnum, vals, color=c, s=s.get("size", 18),
                       label=s.get("label", f"series{si}"), zorder=3)
        ax.set_xticks(xnum)
        ax.set_xticklabels(xticks, rotation=spec.get("xtick_rotation", 0))
    elif kind == "box":
        positions = list(range(1, n + 1))
        for si, s in enumerate(series):
            c = color_of(s.get("color", spec.get("color", "blue")), spec.get("palette_override"))
            colors_used.add(c)
            if "boxes" in s:
                bp = ax.boxplot(s["boxes"], positions=positions, widths=0.5,
                                patch_artist=True, showfliers=True, zorder=3)
                for p in bp["boxes"]:
                    p.set_facecolor(c)
                    p.set_edgecolor("#111111")
                if s.get("label"):
                    ax.plot([], [], color=c, label=s["label"])
        ax.set_xticks(positions)
        ax.set_xticklabels(xticks)
    else:
        log.append({"level": "warning", "msg": f"chart type '{kind}' unsupported, skipped"})
        return

    xl = spec.get("x_label")
    if xl:
        ax.set_xlabel(f"{xl.get('text', '')} ({xl.get('unit')})" if xl.get("unit")
                      else xl.get("text", ""), fontsize=8.5)
    yl = spec.get("y_label")
    if yl:
        ax.set_ylabel(f"{yl.get('text', '')} ({yl.get('unit')})" if yl.get("unit")
                      else yl.get("text", ""), fontsize=8.5)
    if spec.get("title"):
        ax.set_title(spec["title"], fontsize=9)
    if spec.get("legend", len(series) > 1):
        ax.legend(fontsize=7, frameon=False, loc=spec.get("legend_loc", "best"))
    ax.tick_params(labelsize=7.5)
    ax.grid(axis="y", color="#dddddd", linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)
    ax.set_gid("layer-panels")
    return colors_used


def draw_image_panel(ax, spec, log, spec_dir):
    path = resolve_file(spec.get("file"), spec_dir)
    if not path or not os.path.exists(path):
        log.append({"level": "error", "msg": f"image panel file missing: {path}"})
        return
    img = plt.imread(path)
    ax.imshow(img, interpolation="none", zorder=2)
    ax.set_axis_off()
    if spec.get("caption"):
        t = ax.text(0.5, -0.04, spec["caption"], transform=ax.transAxes, fontsize=7.5,
                    ha="center", va="top", wrap=True, family=ax.figure._cjk_font)
        t.set_gid("layer-labels")


def draw_panel(fig, ax, panel, renderer, entities_index, log, axes_rect, spec_dir):
    """Populate one panel."""
    kind = panel.get("kind", "schematic")
    panel_id = panel.get("id", "panel")
    ax.set_gid("layer-panels")
    if kind == "chart":
        colors_used = draw_chart(ax, panel, renderer, log, spec_dir)
        panel["_colors_used"] = sorted(colors_used or [])
        return
    if kind == "image":
        draw_image_panel(ax, panel, log, spec_dir)
        return
    if kind == "text":
        draw_text_panel(ax, panel, renderer, log)
        return
    # schematic / flowchart / mechanism / legend
    xlim = panel.get("xlim", [0, 1000])
    ylim = panel.get("ylim", [0, 1000])
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_axis_off()
    if panel.get("background"):
        ax.set_facecolor(panel["background"])
    entities = {}
    panel_ref = panel.get("source_ref")
    for ent in panel.get("entities", []):
        if not ent.get("id"):
            log.append({"level": "warning", "msg": f"panel {panel_id}: entity without id skipped"})
            continue
        if not ent.get("source_ref") and panel_ref:
            ent["source_ref"] = panel_ref
        entities[ent["id"]] = ent
        draw_node(ax, ent, renderer, log)
    for rel in panel.get("relations", []):
        if not rel.get("source_ref") and panel_ref:
            rel["source_ref"] = panel_ref
        draw_relation(ax, rel, entities, renderer, log)
    for sb in panel.get("scalebars", []):
        if not sb.get("source_ref") and panel_ref:
            sb["source_ref"] = panel_ref
        draw_scalebar(ax, sb, log)
    if panel.get("legend"):
        for entry in panel["legend"].get("entries", []):
            if not entry.get("source_ref") and panel_ref:
                entry["source_ref"] = panel_ref
        draw_panel_legend(ax, panel["legend"], renderer, log)
    if panel.get("title"):
        t = ax.text(0.01, 0.995, panel["title"], transform=ax.transAxes, fontsize=9.5,
                    ha="left", va="top", weight="bold", family=fig._cjk_font, zorder=6)
        t.set_gid("layer-titles")
    if panel.get("caption"):
        t = ax.text(0.5, 0.005, panel["caption"], transform=ax.transAxes, fontsize=7.5,
                    ha="center", va="bottom", family=fig._cjk_font, zorder=6)
        t.set_gid("layer-labels")
    panel["_entities"] = list(entities.keys())


def draw_panel_legend(ax, legend_spec, renderer, log):
    x, y = legend_spec.get("x", 70), legend_spec.get("y", 70)
    dy = legend_spec.get("spacing", 36)
    horizontal = legend_spec.get("orientation", "vertical") == "horizontal"
    pitch = legend_spec.get("pitch", 200)
    entries = legend_spec.get("entries", [])
    for i, entry in enumerate(entries):
        if horizontal:
            xx, yy = x + i * pitch, y
        else:
            xx, yy = x, y - i * dy
        c = color_of(entry.get("color", "gray"), legend_spec.get("palette_override"))
        ax.add_patch(Rectangle((xx, yy - 6), 16, 12, facecolor=c, edgecolor="#111111",
                               linewidth=0.8, zorder=6, gid="layer-legends"))
        draw_centered_text(ax, renderer, xx + 26, yy, entry.get("text", ""),
                           entry.get("fontsize", 8), "#111111", "layer-legends",
                           ha="left",
                           max_w=min(legend_spec.get("max_w", 340),
                                     pitch - 30 if horizontal else 340),
                           shrink=True)
        if entry.get("evidence") and legend_spec.get("show_evidence"):
            t = ax.text(xx + 22, yy - 11, entry["evidence"], fontsize=5.5,
                        color="#666666", family=ax.figure._cjk_font)
            t.set_gid("layer-labels")


def draw_text_panel(ax, panel, renderer, log):
    """kind 'text': wrapped paragraph panel (conclusion / takeaways)."""
    ax.set_xlim(0, 1000)
    ax.set_ylim(0, 1000)
    ax.set_axis_off()
    text = panel.get("text", "")
    align = panel.get("align", "left")
    fontsize = panel.get("fontsize", 8)
    max_w = panel.get("max_width", 0.94) * 1000
    # line height in data units: pts -> px -> data (xlim==ylim==1000)
    def line_h(fs):
        return fs * ax.figure.dpi / 72.0 * 1.4 * (1000.0 / max(ax.bbox.height, 1))
    # shrink until the wrapped block fits the panel height
    for attempt in range(6):
        lines = wrap_label(ax, renderer, text, fontsize, max_w)
        if line_h(fontsize) * len(lines) <= 920 or attempt == 5:
            break
        fontsize = max(fontsize * 0.85, 5.0)
    # offsets in pixels, converted to data units (robust to panel height)
    def px2data(p):
        h = max(ax.bbox.height, 1)
        return p * (1000.0 / h)
    title_h = px2data(38) if panel.get("title") else 0
    top_margin = px2data(10)
    y = 1000 - top_margin - title_h
    ha = {"left": "left", "center": "center", "right": "right"}.get(align, "left")
    x = {"left": 10, "center": 500, "right": 990}.get(align, 10)
    for line in lines:
        t = ax.text(x, y, line, fontsize=fontsize, ha=ha, va="top",
                    family=ax.figure._cjk_font, zorder=5)
        t.set_gid("layer-labels")
        y -= line_h(fontsize)
    if panel.get("title"):
        t = ax.text(10, 1000 - top_margin, panel["title"], fontsize=9.5, ha="left",
                    va="top", weight="bold", family=ax.figure._cjk_font, zorder=6)
        t.set_gid("layer-titles")


def auto_layout(panels, width_mm, height_mm):
    """Assign regions automatically by role when panels omit `region`.

    Roles: question, method, result, conclusion, panel, legend.
    Grid: question | method on row 1; result | (next) on row 2;
    conclusion/legend become full-width strips at the bottom.
    """
    full = [p for p in panels if p.get("role") in ("conclusion", "legend", "text")]
    grid = [p for p in panels if p not in full]
    n_full = len(full)
    strip_h = 0.075
    strip_gap = 0.006
    rows, cols = 2, 2
    if len(grid) <= 2:
        rows, cols = 1, len(grid) or 1
    elif len(grid) <= 4:
        rows, cols = 2, 2
    else:
        rows, cols = 2, math.ceil(len(grid) / 2)
    top = 0.935
    bottom = (strip_h + strip_gap) * n_full + 0.055
    avail_h = top - bottom
    margin_x, margin_y = 0.015, 0.008
    cell_w = (1.0 - 2 * margin_x) / cols
    cell_h = (avail_h - (rows - 1) * margin_y) / rows
    for i, p in enumerate(grid):
        r, c = divmod(i, cols)
        p["region"] = [margin_x + c * cell_w,
                       top - (r + 1) * cell_h - r * margin_y,
                       cell_w - 0.004, cell_h - 0.004]
    for i, p in enumerate(full):
        p["region"] = [margin_x, 0.018 + i * (strip_h + strip_gap),
                       1.0 - 2 * margin_x, strip_h]
    return panels


def auto_arrange(panel):
    """Assign entity positions/sizes when omitted: horizontal chain, wrap at 4."""
    ents = panel.get("entities", [])
    if not ents:
        return panel
    xlim = panel.get("xlim", [0, 1000])
    ylim = panel.get("ylim", [0, 700])
    n = len(ents)
    if n <= 3:
        per_row = n
        rows = 1
    else:
        per_row = math.ceil(n / 2)
        rows = 2
    # estimate label width
    for i, e in enumerate(ents):
        if "x" in e and "y" in e:
            continue
        label = e.get("label", "")
        w = max(min(160 + 7.2 * len(label), 330), 120)
        h = e.get("h", 100)
        e.setdefault("fontsize", 7.5)
        r, c = divmod(i, per_row)
        span = xlim[1] - xlim[0]
        yspan = ylim[1] - ylim[0]
        x = xlim[0] + span * (c + 0.5) / per_row
        y = ylim[1] - yspan * (r + 0.5) / rows
        if rows == 1:
            y = (ylim[0] + ylim[1]) / 2
        e.setdefault("x", x)
        e.setdefault("y", y)
        e.setdefault("w", w)
        e.setdefault("h", h)
    return panel


def render(spec_path, outdir, dpi=300, log_path=None):
    global CURRENT_LOG
    CURRENT_LOG = []
    spec = load_json(spec_path)
    spec_dir = os.path.dirname(os.path.abspath(spec_path))
    os.makedirs(outdir, exist_ok=True)
    log = []

    # figure geometry ------------------------------------------------------
    width_mm = float(spec.get("canvas", {}).get("width_mm", 180))
    height_mm = float(spec.get("canvas", {}).get("height_mm", 210))
    panels = spec.get("panels", [])
    if spec.get("layout") == "auto":
        auto_layout(panels, width_mm, height_mm)
    for p in panels:
        if p.get("kind") in ("schematic", "flowchart", "mechanism", "legend"):
            auto_arrange(p)
    fig = plt.figure(figsize=(width_mm / 25.4, height_mm / 25.4), dpi=dpi,
                     facecolor="white")
    fig._cjk_font = None

    # font selection --------------------------------------------------------
    all_text = json.dumps(spec, ensure_ascii=False)
    need_cjk = has_cjk(all_text)
    font = find_font(prefer_cjk=need_cjk)
    if need_cjk and font in DEFAULT_FONTS:
        log.append({"level": "warning",
                    "msg": f"CJK text present but no CJK font found; using '{font}'. "
                           "PNG/PDF will render via raster glyph fallback; check exported files."})
    fig._cjk_font = font
    plt.rcParams["font.family"] = font
    plt.rcParams["svg.fonttype"] = "none"
    plt.rcParams["pdf.fonttype"] = 42
    plt.rcParams["ps.fonttype"] = 42

    # panels ----------------------------------------------------------------
    if not panels:
        log.append({"level": "error", "msg": "spec has no panels"})
    for p in panels:
        region = p.get("region", [0.0, 0.0, 1.0, 1.0])
        ax = fig.add_axes(region)
        ax.set_gid("layer-panels")
    fig.canvas.draw()  # first pass so bbox/extents are available
    renderer = fig.canvas.get_renderer()
    # re-draw panels now that the renderer exists (text fitting needs it)
    for p, ax in zip(panels, fig.axes):
        ax.clear()
        draw_panel(fig, ax, p, renderer, {}, log, None, spec_dir)
    if spec.get("title"):
        fig.suptitle(spec["title"], fontsize=12, weight="bold", y=0.985)
    if spec.get("footnote"):
        fig.text(0.5, 0.012, spec["footnote"], fontsize=6.5, ha="center", color="#444444")

    # exports ---------------------------------------------------------------
    svg_path = os.path.join(outdir, "figure.svg")
    pdf_path = os.path.join(outdir, "figure.pdf")
    png_path = os.path.join(outdir, "figure.png")
    results = {}
    try:
        fig.savefig(svg_path, format="svg", bbox_inches="tight")
        results["svg_bytes"] = os.path.getsize(svg_path)
    except Exception as e:
        log.append({"level": "error", "msg": f"SVG export failed: {e}"})
    try:
        fig.savefig(pdf_path, format="pdf", bbox_inches="tight",
                    metadata={"Title": spec.get("title", "Graphical abstract"),
                              "Creator": f"ga_render {SKILL_VERSION}",
                              "Author": spec.get("meta", {}).get("author", "")})
        results["pdf_bytes"] = os.path.getsize(pdf_path)
    except Exception as e:
        log.append({"level": "error", "msg": f"PDF export failed: {e}"})
    try:
        fig.savefig(png_path, format="png", dpi=dpi, bbox_inches="tight",
                    facecolor="white")
        results["png_bytes"] = os.path.getsize(png_path)
        results["png_dpi"] = dpi
        try:
            from PIL import Image
            with Image.open(png_path) as im:
                results["png_pixels"] = list(im.size)
        except Exception:
            pass
    except Exception as e:
        log.append({"level": "error", "msg": f"PNG export failed: {e}"})

    # CJK text-as-path variant (still editable vector, glyphs as outlines)
    if need_cjk and font in DEFAULT_FONTS:
        try:
            plt.rcParams["svg.fonttype"] = "path"
            cjk_path = os.path.join(outdir, "figure_textpaths.svg")
            fig.savefig(cjk_path, format="svg", bbox_inches="tight")
            plt.rcParams["svg.fonttype"] = "none"
            results["svg_textpaths_bytes"] = os.path.getsize(cjk_path)
            log.append({"level": "info",
                        "msg": "figure_textpaths.svg written (text as outlines for CJK-safe viewing)"})
        except Exception as e:
            log.append({"level": "warning", "msg": f"text-path SVG variant failed: {e}"})

    # render log ------------------------------------------------------------
    log.extend(CURRENT_LOG)
    used = {"layers": ["layer-panels", "layer-entities", "layer-relations",
                       "layer-labels", "layer-legends", "layer-scalebars", "layer-titles"]}
    used["fonts"] = [font]
    used["cjk"] = need_cjk
    out = {"skill_version": SKILL_VERSION,
           "spec": os.path.abspath(spec_path),
           "width_mm": width_mm, "height_mm": height_mm, "dpi": dpi,
           "files": results, "fonts": used, "warnings": log}
    log_path = log_path or os.path.join(outdir, "render_log.json")
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    plt.close(fig)
    return out


def main():
    ap = argparse.ArgumentParser(description="Render a graphical abstract from figure_spec.json")
    ap.add_argument("spec", help="path to figure_spec.json")
    ap.add_argument("outdir", help="output directory")
    ap.add_argument("--dpi", type=int, default=300)
    args = ap.parse_args()
    out = render(args.spec, args.outdir, dpi=args.dpi)
    errors = [w for w in out["warnings"] if w["level"] == "error"]
    print(json.dumps({k: out[k] for k in ("files", "fonts")}, ensure_ascii=False, indent=2))
    for w in out["warnings"]:
        print(f"[{w['level']}] {w['msg']}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
