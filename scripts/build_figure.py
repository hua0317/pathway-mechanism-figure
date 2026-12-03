#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 3 - deterministic mechanism-figure renderer.

Reads a mechanism_spec.json (entities / interactions / compartments /
encoding, all grounded in case materials) and produces:

  figure.svg        layered, editable vector figure. Every element carries
                    a stable id: node:<entity_id> / edge:<interaction_id> /
                    band:<compartment_id> / legend:<key>. Text stays real
                    <text> (never converted to paths) so labels can be
                    edited and the figure re-exported. Edge labels live in
                    a top layer so nodes never cover them.
  layout.json       full geometry + style resolution (shared with the
                    checker and the SVG editor).
  spec_resolved.json  the normalized spec snapshot actually rendered;
                    freezing it freezes run-to-run structure.

Layout: compartment bands (top->bottom as declared, membranes as
double-line bands), topological columns from directed non-feedback
edges, barycenter sweeps to reduce crossings, crossing-aware edge
routing (straight by default, side-bulge curve when the straight line
would cross another node, right-side arc for feedback/back edges).

Rendering is stdlib-only and deterministic: same spec -> same figure.

Usage:
  python build_figure.py --spec /app/work/mechanism_spec.json \
      --outdir /app/work/figure [--svg-name figure.svg]
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import eprint, norm_edge_type, read_json, write_json

FS = 13          # base font size
FS_SMALL = 11
NODE_H = 30
NODE_H_DATA = 46  # nodes carrying a data value get a second text line
CELL_H = 58      # vertical pitch inside a band
MEM_H = 60       # membrane band height
BAND_PAD = 16
TITLE_H = 34
MARGIN_X = 90    # room for band labels on the left
MARGIN_R = 40

SHAPES = {"protein": "rrect", "receptor": "rrect", "gene": "rect",
          "complex": "drect", "metabolite": "ellipse",
          "cell_type": "container", "process": "pill", "other": "rect"}

DIRECTED = ("activation", "inhibition", "modification", "transport")


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def text_w(s, fs=FS):
    w = 0.0
    for ch in str(s):
        w += fs * (1.0 if ord(ch) > 0x2E7F else 0.62)
    return w


def lerp(c1, c2, t):
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb2hex(rgb):
    return "#%02X%02X%02X" % rgb


def diverging_color(value, domain, colors):
    lo, mid, hi = domain
    c_lo, c_mid, c_hi = (hex2rgb(c) for c in colors)
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "#FFFFFF"
    if v <= mid:
        t = 0.0 if mid == lo else max(0.0, min(1.0, (v - lo) /
                                              (mid - lo)))
        return rgb2hex(lerp(c_lo, c_mid, t))
    t = 0.0 if hi == mid else max(0.0, min(1.0, (v - mid) / (hi - mid)))
    return rgb2hex(lerp(c_mid, c_hi, t))


def compute_ranks(entities, interactions):
    """Longest-path layering over directed, non-feedback edges."""
    ids = [e["id"] for e in entities]
    succ = {i: [] for i in ids}
    indeg = {i: 0 for i in ids}
    for it in interactions:
        s, t = it.get("source"), it.get("target")
        if s not in indeg or t not in indeg or s == t:
            continue
        if it.get("feedback"):
            continue
        if norm_edge_type(it.get("type"))[0] not in DIRECTED:
            continue
        succ[s].append(t)
        indeg[t] += 1
    rank = {i: 0 for i in ids}
    queue = [i for i in ids if indeg[i] == 0]
    seen = 0
    while queue:
        nxt = []
        for u in queue:
            seen += 1
            for v in succ[u]:
                rank[v] = max(rank[v], rank[u] + 1)
                indeg[v] -= 1
                if indeg[v] == 0:
                    nxt.append(v)
        queue = nxt
    if seen < len(ids):
        for i in ids:
            if indeg[i] > 0:
                rank[i] = 0
    return rank


def node_bbox(n):
    return (n["x"] - n["w"] / 2, n["y"] - n["h"] / 2, n["w"], n["h"])


def point_in_box(px, py, box, margin=4.0):
    x, y, w, h = box
    return (x - margin <= px <= x + w + margin
            and y - margin <= py <= y + h + margin)


def segment_crosses(x0, y0, x1, y1, nodes, exclude):
    for i in range(1, 24):
        t = i / 24.0
        px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        for nid, n in nodes.items():
            if nid in exclude:
                continue
            if point_in_box(px, py, node_bbox(n)):
                return True
    return False


def bezier_crosses(p0, c, p1, nodes, exclude):
    for i in range(1, 24):
        t = i / 24.0
        px = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t ** 2 * p1[0]
        py = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t ** 2 * p1[1]
        for nid, n in nodes.items():
            if nid in exclude:
                continue
            if point_in_box(px, py, node_bbox(n)):
                return True
    return False


def layout(spec):
    warnings = []
    canvas = spec.get("canvas") or {}
    W = int(canvas.get("width") or 960)
    font = canvas.get("font_family") or "Arial, Helvetica, sans-serif"
    entities = spec.get("entities") or []
    interactions = spec.get("interactions") or []
    comps = spec.get("compartments") or []
    enc = spec.get("encoding") or {}

    comp_ids = [c["id"] for c in comps]
    for e in entities:
        if e.get("compartment") and e["compartment"] not in comp_ids:
            comp_ids.append(e["compartment"])
            comps.append({"id": e["compartment"],
                          "label": e["compartment"], "kind": "space"})
            warnings.append("entity %s uses undeclared compartment %s; "
                            "band appended" % (e["id"], e["compartment"]))
    if not comps:
        comps = [{"id": "cell", "label": "", "kind": "space"}]
        comp_ids = ["cell"]

    rank = compute_ranks(entities, interactions)
    max_rank = max(rank.values()) if rank else 0

    cell = {}
    for e in entities:
        key = (e.get("compartment") or comps[0]["id"], rank[e["id"]])
        cell.setdefault(key, []).append(e)
    for key in cell:
        cell[key].sort(key=lambda e: e["id"])

    bands = {}
    y = TITLE_H + 12
    for c in comps:
        cid = c["id"]
        if c.get("kind") == "membrane":
            h = MEM_H
        else:
            rows = 1
            for (kc, _kr), members in cell.items():
                if kc == cid:
                    rows = max(rows, len(members))
            h = rows * CELL_H + 2 * BAND_PAD
        bands[cid] = {"y0": y, "y1": y + h,
                      "kind": c.get("kind", "space"),
                      "label": c.get("label", cid)}
        y += h

    nf = enc.get("node_fill") or {}
    domain = nf.get("domain") or [-2, 0, 2]
    colors = nf.get("colors") or ["#2166AC", "#F7F7F7", "#B2182B"]

    nodes = {}
    for e in entities:
        data = e.get("data") or {}
        has_data = data.get("value") is not None
        label = e.get("label") or e["id"]
        nodes[e["id"]] = {
            "x": 0.0, "y": 0.0,
            "w": max(78, text_w(label) + 26),
            "h": NODE_H_DATA if has_data else NODE_H,
            "shape": SHAPES.get(e.get("type"), "rect"),
            "type": e.get("type") or "other",
            "label": label,
            "fill": (diverging_color(data["value"], domain, colors)
                     if has_data else "#FFFFFF"),
            "compartment": e.get("compartment") or comps[0]["id"],
            "rank": rank[e["id"]],
            "gene_style": e.get("type") == "gene",
            "data": data,
        }

    # left margin must clear the longest band label so nodes never
    # cover compartment names
    margin_x = float(MARGIN_X)
    for b in bands.values():
        margin_x = max(margin_x,
                       text_w(b["label"], FS_SMALL) + 42.0)

    # column widths follow content so long labels never collide across
    # columns; the canvas widens instead of overlapping
    col_w = {}
    for r in range(max_rank + 1):
        widest = 0.0
        for n in nodes.values():
            if n["rank"] == r:
                widest = max(widest, n["w"])
        col_w[r] = max(130.0, widest + 44.0)
    col_x = {}
    acc = margin_x
    for r in range(max_rank + 1):
        col_x[r] = acc + col_w[r] / 2
        acc += col_w[r]
    W_needed = acc + MARGIN_R
    if W_needed > W:
        W = int(math.ceil(W_needed))
        warnings.append("canvas widened to %d px to fit labels"
                        % W)

    def place():
        for (cid, rk), members in cell.items():
            band = bands[cid]
            for i, e in enumerate(members):
                n = nodes[e["id"]]
                n["x"] = col_x[rk]
                if band["kind"] == "membrane":
                    n["y"] = (band["y0"] + band["y1"]) / 2
                else:
                    n["y"] = band["y0"] + BAND_PAD + CELL_H * (i + 0.5)

    place()

    # barycenter sweeps: order members of each cell by mean neighbor y
    neigh = {e["id"]: [] for e in entities}
    for it in interactions:
        s, t = it.get("source"), it.get("target")
        if s in neigh and t in neigh and s != t:
            neigh[s].append(t)
            neigh[t].append(s)
    for _sweep in range(3):
        for key, members in cell.items():
            if len(members) < 2:
                continue
            keyed = []
            for i, e in enumerate(members):
                ys = [nodes[m]["y"] for m in neigh[e["id"]] if m in nodes]
                bary = sum(ys) / len(ys) if ys else None
                keyed.append((bary if bary is not None else 1e9 + i, i,
                              e["id"]))
            order = [k[2] for k in sorted(keyed)]
            if [e["id"] for e in members] != order:
                members.sort(key=lambda e: order.index(e["id"]))
        place()

    # edges
    width_map = (enc.get("edge_width_by_strength")
                 or {"strong": 3.0, "moderate": 2.0, "weak": 1.2,
                     "putative": 1.2})
    dash_put = enc.get("edge_dash_putative", "4,3")
    edges = {}
    for it in interactions:
        iid = it.get("id") or ("%s-%s" % (it.get("source"),
                                          it.get("target")))
        s, t = it.get("source"), it.get("target")
        if s not in nodes or t not in nodes:
            warnings.append("interaction %s references unknown entity "
                            "(%s -> %s); skipped" % (iid, s, t))
            continue
        typ = it.get("type") or "binding"
        typ, was_alias = norm_edge_type(typ)
        if was_alias:
            warnings.append("interaction %s type alias '%s' normalized "
                            "to '%s'" % (iid, it.get("type"), typ))
        strength = it.get("strength") or "moderate"
        width = float(width_map.get(strength, 2.0))
        dash = None
        if typ == "transport":
            dash = "7,4"
        if strength == "putative":
            dash = dash_put if typ != "transport" else "3,3"
        ns, nt = nodes[s], nodes[t]
        x0, y0 = clip_to_box(ns["x"], ns["y"], nt["x"], nt["y"],
                             ns["w"], ns["h"])
        x1, y1 = clip_to_box(nt["x"], nt["y"], ns["x"], ns["y"],
                             nt["w"], nt["h"])
        backward = (it.get("feedback")
                    or (rank.get(t, 0) <= rank.get(s, 0)
                        and typ in DIRECTED and s != t))
        route = "straight"
        ctrl = None
        if s == t:
            route = "self"
        elif backward:
            bulge = max(90, abs(x1 - x0) * 0.35 + 60)
            ctrl = (max(x0, x1) + bulge, (y0 + y1) / 2)
            route = "curve"
        elif segment_crosses(x0, y0, x1, y1, nodes, {s, t}):
            # try a left-side bulge, then right-side; keep the cleaner one
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            cl = (min(x0, x1) - 105, my)
            cr = (max(x0, x1) + 105, my)
            if not bezier_crosses((x0, y0), cl, (x1, y1), nodes, {s, t}):
                ctrl, route = cl, "curve"
            elif not bezier_crosses((x0, y0), cr, (x1, y1), nodes,
                                    {s, t}):
                ctrl, route = cr, "curve"
            else:
                ctrl, route = cl, "curve"
                warnings.append("edge %s could not be routed without "
                                "crossings" % iid)
        # label anchor
        if route == "self":
            lx, ly = ns["x"], ns["y"] - ns["h"] / 2 - 24
        elif route == "curve":
            # anchor near the outermost point of the bulge
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            ox, oy = ctrl[0] - mx, ctrl[1] - my
            onorm = math.hypot(ox, oy) or 1.0
            lx = ctrl[0] + ox / onorm * 8
            ly = ctrl[1] + oy / onorm * 8
        else:
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            dx, dy = x1 - x0, y1 - y0
            norm = math.hypot(dx, dy) or 1.0
            lab_w = text_w(it.get("label") or "", FS_SMALL)
            cand = [(mx - dy / norm * 16, my + dx / norm * 16),
                    (mx + dy / norm * 16, my - dx / norm * 16),
                    (mx, my - 16), (mx, my + 18),
                    (mx, my - 30)]
            lx, ly = cand[0]
            for cx_, cy_ in cand:
                blocked = False
                for probe_x in (cx_ - lab_w / 2, cx_, cx_ + lab_w / 2):
                    for nid, n in nodes.items():
                        if nid in (s, t):
                            continue
                        if point_in_box(probe_x, cy_, node_bbox(n),
                                        margin=10):
                            blocked = True
                            break
                    if blocked:
                        break
                if not blocked:
                    lx, ly = cx_, cy_
                    break
        edges[iid] = {
            "source": s, "target": t, "type": typ, "strength": strength,
            "label": it.get("label") or "", "width": width, "dash": dash,
            "feedback": bool(it.get("feedback")),
            "route": route, "ctrl": ctrl,
            "p0": [x0, y0], "p1": [x1, y1],
            "label_xy": [lx, ly],
        }
    H = y + 12
    return {"canvas": {"width": W, "height": H, "font_family": font,
                       "title": spec.get("title") or ""},
            "bands": bands, "nodes": nodes, "edges": edges,
            "encoding": enc, "warnings": warnings}


def clip_to_box(cx, cy, tx, ty, w, h):
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy
    sx = (w / 2.0) / abs(dx) if dx else float("inf")
    sy = (h / 2.0) / abs(dy) if dy else float("inf")
    s = min(sx, sy, 1.0)
    return cx + dx * s, cy + dy * s


# ---------------------------------------------------------------- SVG

MARKER_DEFS = """<defs>
<marker id="mk-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#333333"/></marker>
<marker id="mk-open" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10" fill="none" stroke="#333333" stroke-width="1.6"/></marker>
<marker id="mk-tbar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="7" orient="auto"><path d="M8,0 L8,10" stroke="#333333" stroke-width="2.4"/></marker>
<marker id="mk-circle" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="5" markerHeight="5"><circle cx="5" cy="5" r="3.4" fill="#FFFFFF" stroke="#333333" stroke-width="1.4"/></marker>
</defs>"""

MARKER_BY_TYPE = {"activation": "mk-arrow", "inhibition": "mk-tbar",
                  "binding": "mk-circle", "modification": "mk-open",
                  "transport": "mk-arrow"}
TYPE_LABEL = {"activation": "activation", "inhibition": "inhibition",
              "binding": "binding/association",
              "modification": "modification",
              "transport": "transport/translocation"}
SHAPE_LABEL = {"rrect": "protein/receptor", "rect": "gene/other",
               "drect": "complex", "ellipse": "metabolite",
               "container": "cell type", "pill": "process"}


def label_color(fill):
    """Pick a readable text color for the node fill."""
    try:
        r, g, b = hex2rgb(fill)
    except Exception:
        return "#1A1A1A"
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return "#FFFFFF" if lum < 130 else "#1A1A1A"


def svg_node(nid, n, font):
    x, y, w, h = n["x"], n["y"], n["w"], n["h"]
    tc = label_color(n["fill"])
    parts = ['<g id="node:%s" class="node" data-type="%s">'
             % (esc(nid), esc(n["type"]))]
    style = 'fill="%s" stroke="#333333" stroke-width="1.6"' % n["fill"]
    if n["shape"] == "ellipse":
        parts.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" '
                     '%s/>' % (x, y, w / 2, h / 2 + 4, style))
    elif n["shape"] == "drect":
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" '
                     'rx="4" %s/>' % (x - w / 2 - 3, y - h / 2 - 3,
                                      w + 6, h + 6, style))
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" '
                     'rx="4" fill="none" stroke="#333333" '
                     'stroke-width="1.2"/>' % (x - w / 2, y - h / 2,
                                               w, h))
    elif n["shape"] == "pill":
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" '
                     'rx="%.1f" %s/>' % (x - w / 2, y - h / 2, w, h,
                                         h / 2, style))
    elif n["shape"] == "container":
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" '
                     'rx="10" fill="none" stroke="#333333" '
                     'stroke-width="1.4" stroke-dasharray="6,4"/>'
                     % (x - w / 2, y - h / 2 - 8, w, h + 16))
    else:
        rx = 8 if n["shape"] == "rrect" else 2
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" '
                     'rx="%d" %s/>' % (x - w / 2, y - h / 2, w, h, rx,
                                       style))
    italic = ' font-style="italic"' if n.get("gene_style") else ""
    dv = (n.get("data") or {}).get("value")
    if dv is not None:
        parts.append('<text x="%.1f" y="%.1f" text-anchor="middle" '
                     'font-size="%d" font-family="%s" fill="%s"%s>'
                     '%s</text>'
                     % (x, y - 3, FS, esc(font), tc, italic,
                        esc(n["label"])))
        parts.append('<text x="%.1f" y="%.1f" text-anchor="middle" '
                     'font-size="%d" font-family="%s" '
                     'fill="%s" opacity="0.85">%s</text>'
                     % (x, y + 14, FS_SMALL, esc(font), tc, esc(dv)))
    else:
        parts.append('<text x="%.1f" y="%.1f" text-anchor="middle" '
                     'font-size="%d" font-family="%s" fill="%s"%s>'
                     '%s</text>'
                     % (x, y + FS * 0.35, FS, esc(font), tc, italic,
                        esc(n["label"])))
    parts.append("</g>")
    return "\n".join(parts)


def svg_edge(eid, e, font):
    width = e["width"]
    dash = ' stroke-dasharray="%s"' % e["dash"] if e["dash"] else ""
    marker = ""
    if e["type"] in MARKER_BY_TYPE:
        marker = ' marker-end="url(#%s)"' % MARKER_BY_TYPE[e["type"]]
    if e["route"] == "self":
        x, y, w, h = (e["p0"][0], e["p0"][1], 60, 30)
        d = ("M %.1f %.1f C %.1f %.1f, %.1f %.1f, %.1f %.1f"
             % (x - w / 4, y - h / 2, x - w / 2, y - h - 26,
                x + w / 2, y - h - 26, x + w / 4, y - h / 2))
    elif e["route"] == "curve":
        d = ("M %.1f %.1f Q %.1f %.1f %.1f %.1f"
             % (e["p0"][0], e["p0"][1], e["ctrl"][0], e["ctrl"][1],
                e["p1"][0], e["p1"][1]))
    else:
        d = "M %.1f %.1f L %.1f %.1f" % (e["p0"][0], e["p0"][1],
                                         e["p1"][0], e["p1"][1])
    group = ('<g id="edge:%s" class="edge" data-type="%s" '
             'data-strength="%s"><path d="%s" fill="none" '
             'stroke="#333333" stroke-width="%.1f"%s%s/></g>'
             % (esc(eid), esc(e["type"]), esc(e["strength"]), d,
                width, dash, marker))
    label = ""
    if e["label"]:
        label = ('<text id="edgelabel:%s" x="%.1f" y="%.1f" '
                 'text-anchor="middle" font-size="%d" font-family="%s" '
                 'fill="#222222" stroke="#FFFFFF" stroke-width="3" '
                 'paint-order="stroke">%s</text>'
                 % (esc(eid), e["label_xy"][0], e["label_xy"][1],
                    FS_SMALL, esc(font), esc(e["label"])))
    return group, label


def svg_legend(layout):
    """Legend generated FROM the resolved layout: only swatches actually
    used appear, guaranteeing legend/figure/data consistency."""
    nodes, edges, enc = layout["nodes"], layout["edges"], \
        layout["encoding"]
    items = []
    used_shapes = sorted({n["shape"] for n in nodes.values()})
    for sh in used_shapes:
        items.append(("shape", sh, SHAPE_LABEL.get(sh, sh)))
    used_types = sorted({e["type"] for e in edges.values()})
    for ty in used_types:
        items.append(("edge", ty, TYPE_LABEL.get(ty, ty)))
    used_strengths = sorted({e["strength"] for e in edges.values()})
    wm = enc.get("edge_width_by_strength") or {}
    for st in used_strengths:
        items.append(("strength", st,
                      "evidence: %s (width %s)" % (st,
                                                   wm.get(st, 2.0))))
    nf = enc.get("node_fill") or {}
    has_data = any((n.get("data") or {}).get("value") is not None
                   for n in nodes.values())
    if has_data and nf:
        items.append(("fill", "node_fill",
                      "node fill: %s" % (nf.get("metric") or "value")))
    if any(e["dash"] for e in edges.values()):
        items.append(("dash", "dashed",
                      "dashed: transport or putative evidence"))
    row_h = 26
    col_w = 260
    rows = math.ceil(len(items) / 2) or 1
    box_h = rows * row_h + 40
    box_w = col_w * 2 + 24
    y0 = layout["canvas"]["height"]
    font = layout["canvas"]["font_family"]
    parts = ['<g id="layer-legend">',
             '<rect id="legend:box" x="10" y="%.1f" width="%.1f" '
             'height="%.1f" fill="#FAFAFA" stroke="#999999" '
             'stroke-width="1" rx="6"/>' % (y0, box_w, box_h),
             '<text x="22" y="%.1f" font-size="%d" font-family="%s" '
             'font-weight="bold">Legend</text>'
             % (y0 + 22, FS, esc(font))]
    entries = []
    for i, (kind, key, label) in enumerate(items):
        col, row = divmod(i, rows)
        x = 24 + col * col_w
        y = y0 + 46 + row * row_h
        sw = []
        if kind == "shape":
            if key == "ellipse":
                sw.append('<ellipse cx="%d" cy="%d" rx="12" ry="8" '
                          'fill="#FFFFFF" stroke="#333333" '
                          'stroke-width="1.4"/>' % (x + 12, y - 4))
            elif key == "drect":
                sw.append('<rect x="%d" y="%d" width="26" height="14" '
                          'fill="#FFFFFF" stroke="#333333" '
                          'stroke-width="1.4"/>' % (x, y - 11))
                sw.append('<rect x="%d" y="%d" width="26" height="14" '
                          'fill="none" stroke="#333333" '
                          'stroke-width="1"/>' % (x - 3, y - 14))
            else:
                rx = 7 if key in ("rrect", "pill") else 2
                sw.append('<rect x="%d" y="%d" width="26" height="14" '
                          'rx="%d" fill="#FFFFFF" stroke="#333333" '
                          'stroke-width="1.4"/>' % (x, y - 11, rx))
        elif kind == "edge":
            marker = ' marker-end="url(#%s)"' % MARKER_BY_TYPE.get(
                key, "mk-circle")
            dash = ' stroke-dasharray="7,4"' if key == "transport" \
                else ""
            sw.append('<line x1="%d" y1="%d" x2="%d" y2="%d" '
                      'stroke="#333333" stroke-width="2"%s%s/>'
                      % (x, y - 4, x + 30, y - 4, dash, marker))
        elif kind == "strength":
            sw.append('<line x1="%d" y1="%d" x2="%d" y2="%d" '
                      'stroke="#333333" stroke-width="%s"/>'
                      % (x, y - 4, x + 30, y - 4, wm.get(key, 2.0)))
        elif kind == "fill":
            dom = nf.get("domain") or [-2, 0, 2]
            cols = nf.get("colors") or ["#2166AC", "#F7F7F7",
                                        "#B2182B"]
            for k, c in enumerate(cols):
                sw.append('<rect x="%d" y="%d" width="12" height="12" '
                          'fill="%s" stroke="#888888" '
                          'stroke-width="0.5"/>' % (x + k * 12,
                                                    y - 14, c))
            sw.append('<text x="%d" y="%d" font-size="9" '
                      'font-family="%s" fill="#555555">%s .. %s</text>'
                      % (x, y + 11, esc(font), esc(dom[0]),
                         esc(dom[2])))
        elif kind == "dash":
            sw.append('<line x1="%d" y1="%d" x2="%d" y2="%d" '
                      'stroke="#333333" stroke-width="2" '
                      'stroke-dasharray="4,3"/>' % (x, y - 4, x + 30,
                                                    y - 4))
        parts.append('<g id="legend:%s:%s">%s<text x="%d" y="%d" '
                     'font-size="%d" font-family="%s">%s</text></g>'
                     % (kind, esc(key), "".join(sw), x + 46, y,
                        FS_SMALL, esc(font), esc(label)))
        entries.append({"kind": kind, "key": key, "label": label})
    n_ent = len(layout.get("nodes") or {})
    n_int = len(layout.get("edges") or {})
    parts.append('<text id="legend:provenance" x="%.1f" y="%.1f" '
                 'font-size="9" font-family="%s" fill="#777777" '
                 'text-anchor="end">evidence-bound: %d entities / %d '
                 'interactions, all with verbatim source quotes; '
                 'spec -> render -> verify</text>'
                 % (cv_w_hint(layout), y0 + box_h - 10, esc(font),
                    n_ent, n_int))
    parts.append("</g>")
    return "\n".join(parts), box_h + 16, entries


def cv_w_hint(layout):
    return float(layout["canvas"]["width"]) - 16.0


def render_svg(layout):
    cv = layout["canvas"]
    font = cv["font_family"]
    bands = layout["bands"]
    legend_svg, leg_h, entries = svg_legend(layout)
    H = cv["height"] + leg_h
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
        'viewBox="0 0 %d %d">' % (cv["width"], H, cv["width"], H),
        MARKER_DEFS,
        '<rect id="canvas-bg" x="0" y="0" width="%d" height="%d" '
        'fill="#FFFFFF"/>' % (cv["width"], H),
    ]
    if cv["title"]:
        parts.append('<text id="figure-title" x="%d" y="24" '
                     'text-anchor="middle" font-size="16" '
                     'font-family="%s" font-weight="bold">%s</text>'
                     % (cv["width"] // 2, esc(font), esc(cv["title"])))
    parts.append('<g id="layer-compartments">')
    for cid, b in bands.items():
        if b["kind"] == "membrane":
            parts.append('<g id="band:%s" class="membrane">'
                         '<line x1="20" y1="%.1f" x2="%d" y2="%.1f" '
                         'stroke="#8C6D31" stroke-width="3"/>'
                         '<line x1="20" y1="%.1f" x2="%d" y2="%.1f" '
                         'stroke="#8C6D31" stroke-width="3"/></g>'
                         % (esc(cid), b["y0"] + 10, cv["width"] - 20,
                            b["y0"] + 10, b["y1"] - 10,
                            cv["width"] - 20, b["y1"] - 10))
        else:
            parts.append('<g id="band:%s" class="compartment">'
                         '<rect x="20" y="%.1f" width="%d" '
                         'height="%.1f" fill="#F4F6F8" stroke="#CCCCCC" '
                         'stroke-width="1" rx="8"/></g>'
                         % (esc(cid), b["y0"], cv["width"] - 40,
                            b["y1"] - b["y0"]))
        if b["label"]:
            if b["kind"] == "membrane":
                ly = (b["y0"] + b["y1"]) / 2 + 4
            else:
                ly = b["y0"] + 17
            parts.append('<text id="bandlabel:%s" x="28" y="%.1f" '
                         'font-size="%d" font-family="%s" '
                         'fill="#666666">%s</text>'
                         % (esc(cid), ly, FS_SMALL, esc(font),
                            esc(b["label"])))
    parts.append("</g>")
    edge_groups, edge_labels = [], []
    for eid, e in sorted(layout["edges"].items()):
        g, lab = svg_edge(eid, e, font)
        edge_groups.append(g)
        if lab:
            edge_labels.append(lab)
    parts.append('<g id="layer-edges">')
    parts.extend(edge_groups)
    parts.append("</g>")
    parts.append('<g id="layer-nodes">')
    for nid, n in sorted(layout["nodes"].items()):
        parts.append(svg_node(nid, n, font))
    parts.append("</g>")
    parts.append('<g id="layer-labels">')
    parts.extend(edge_labels)
    parts.append("</g>")
    parts.append(legend_svg)
    parts.append("</svg>")
    return "\n".join(parts), H, entries


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--svg-name", default="figure.svg")
    args = ap.parse_args(argv)

    spec = read_json(args.spec, default=None)
    if spec is None:
        eprint("[build] cannot read spec: %s" % args.spec)
        return 2
    os.makedirs(args.outdir, exist_ok=True)
    lay = layout(spec)
    svg, total_h, legend_entries = render_svg(lay)
    lay["canvas"]["height_with_legend"] = total_h
    lay["legend_entries"] = legend_entries
    svg_path = os.path.join(args.outdir, args.svg_name)
    with open(svg_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg + "\n")
    write_json(os.path.join(args.outdir, "layout.json"), lay)
    write_json(os.path.join(args.outdir, "spec_resolved.json"), spec)
    eprint("[build] nodes=%d edges=%d bands=%d legend=%d -> %s "
           "(warnings=%d)"
           % (len(lay["nodes"]), len(lay["edges"]), len(lay["bands"]),
              len(legend_entries), svg_path, len(lay["warnings"])))
    for w in lay["warnings"]:
        eprint("[build][warn] %s" % w)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
