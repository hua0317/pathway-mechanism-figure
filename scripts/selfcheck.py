#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Synthetic regression suite for the pathway-mechanism-figure skill.

Builds a small synthetic case (EGF->ERK pathway with a feedback loop)
in a temp directory, then verifies:

  * the positive fixture passes build_figure + check_figure (exit 0);
  * ten-plus negative fixtures are each caught by the intended check
    with a non-zero exit code;
  * edit_svg applies a valid edit and rejects an unmatchable one.

Run:  python selfcheck.py        (exit 0 = all regressions green)
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

FULLTEXT = """<!-- p1 -->
EGF binds the EGFR receptor at the plasma membrane and activates RAS.
RAS activates RAF kinase. RAF phosphorylates MEK on Ser218. MEK
phosphorylates and activates ERK. ERK translocates into the nucleus and
phosphorylates the transcription factor ELK1. ELK1 activates FOS
transcription. DUSP6 inhibits ERK by dephosphorylation, forming a
negative feedback loop. Expression values: EGFR log2FC 1.5, ERK
log2FC 2.0.
"""


def ev(quote):
    return {"source_file": "paper.pdf", "locator": "p1",
            "quote": quote}


def base_spec():
    return {
        "title": "EGF-ERK signaling (synthetic fixture)",
        "mode": "generate",
        "canvas": {"width": 960, "height": 700,
                   "font_family": "Arial, Helvetica, sans-serif"},
        "compartments": [
            {"id": "extracellular", "label": "Extracellular",
             "kind": "space"},
            {"id": "plasma_membrane", "label": "Plasma membrane",
             "kind": "membrane"},
            {"id": "cytoplasm", "label": "Cytoplasm", "kind": "space"},
            {"id": "nucleus", "label": "Nucleus", "kind": "space"},
        ],
        "entities": [
            {"id": "egf", "label": "EGF", "type": "protein",
             "compartment": "extracellular",
             "evidence": ev("EGF binds the EGFR receptor")},
            {"id": "egfr", "label": "EGFR", "type": "receptor",
             "compartment": "plasma_membrane",
             "data": {"value": "1.5", "metric": "log2FC"},
             "evidence": ev("EGF binds the EGFR receptor")},
            {"id": "ras", "label": "RAS", "type": "protein",
             "compartment": "cytoplasm",
             "evidence": ev("activates RAS")},
            {"id": "raf", "label": "RAF", "type": "protein",
             "compartment": "cytoplasm",
             "evidence": ev("RAS activates RAF kinase")},
            {"id": "mek", "label": "MEK", "type": "protein",
             "compartment": "cytoplasm",
             "evidence": ev("RAF phosphorylates MEK on Ser218")},
            {"id": "erk", "label": "ERK", "type": "protein",
             "compartment": "cytoplasm",
             "data": {"value": "2.0", "metric": "log2FC"},
             "evidence": ev("MEK phosphorylates and activates ERK")},
            {"id": "elk1", "label": "ELK1", "type": "protein",
             "compartment": "nucleus",
             "evidence": ev("phosphorylates the transcription "
                            "factor ELK1")},
            {"id": "fos", "label": "FOS", "type": "gene",
             "compartment": "nucleus",
             "evidence": ev("ELK1 activates FOS transcription")},
            {"id": "dusp6", "label": "DUSP6", "type": "protein",
             "compartment": "cytoplasm",
             "evidence": ev("DUSP6 inhibits ERK by dephosphorylation")},
        ],
        "interactions": [
            {"id": "i1", "source": "egf", "target": "egfr",
             "type": "binding", "strength": "strong",
             "evidence": ev("EGF binds the EGFR receptor")},
            {"id": "i2", "source": "egfr", "target": "ras",
             "type": "activation", "strength": "strong",
             "evidence": ev("activates RAS")},
            {"id": "i3", "source": "ras", "target": "raf",
             "type": "activation", "strength": "strong",
             "evidence": ev("RAS activates RAF kinase")},
            {"id": "i4", "source": "raf", "target": "mek",
             "type": "modification", "label": "pS218",
             "strength": "strong",
             "evidence": ev("RAF phosphorylates MEK on Ser218")},
            {"id": "i5", "source": "mek", "target": "erk",
             "type": "modification", "label": "P",
             "strength": "strong",
             "evidence": ev("MEK phosphorylates and activates ERK")},
            {"id": "i6", "source": "erk", "target": "elk1",
             "type": "transport", "label": "nuclear translocation",
             "strength": "moderate",
             "evidence": ev("ERK translocates into the nucleus")},
            {"id": "i7", "source": "elk1", "target": "fos",
             "type": "activation", "strength": "strong",
             "evidence": ev("ELK1 activates FOS transcription")},
            {"id": "i8", "source": "dusp6", "target": "erk",
             "type": "inhibition", "strength": "moderate",
             "feedback": True,
             "evidence": ev("DUSP6 inhibits ERK by dephosphorylation")},
        ],
        "encoding": {
            "node_fill": {"metric": "log2FC", "scale": "diverging",
                          "colors": ["#2166AC", "#F7F7F7", "#B2182B"],
                          "domain": [-2, 0, 2]},
            "edge_width_by_strength": {"strong": 3.0, "moderate": 2.0,
                                       "weak": 1.2, "putative": 1.2},
            "edge_dash_putative": "4,3"},
        "panels": [],
        "notes": "synthetic regression fixture",
    }


def run_py(script, *args):
    r = subprocess.run([sys.executable, os.path.join(HERE, script)]
                       + list(args), capture_output=True, timeout=300)
    out = (r.stdout or b"").decode("utf-8", "replace") + \
        (r.stderr or b"").decode("utf-8", "replace")
    return r.returncode, out


class Fixture:
    def __init__(self, root, extra_text=""):
        self.root = root
        self.parsed = os.path.join(root, "parsed")
        self.work = os.path.join(root, "figure")
        self.check_dir = os.path.join(root, "check")
        os.makedirs(self.parsed, exist_ok=True)
        src = os.path.join(self.parsed, "fulltext_1.md")
        with open(src, "w", encoding="utf-8") as f:
            f.write(FULLTEXT + extra_text)
        with open(os.path.join(self.parsed, "materials.json"), "w",
                  encoding="utf-8") as f:
            json.dump([{"path": "/input/paper.pdf",
                        "role": "mechanism_source_pdf",
                        "size_bytes": len(FULLTEXT),
                        "extracted_to": src, "backend": "fixture",
                        "pages": 1}], f)
        with open(os.path.join(self.parsed, "datafiles.json"), "w",
                  encoding="utf-8") as f:
            json.dump([], f)
        self.spec_path = os.path.join(root, "spec.json")
        self.svg = os.path.join(self.work, "figure.svg")
        self.layout = os.path.join(self.work, "layout.json")

    def write_spec(self, spec):
        with open(self.spec_path, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)

    def build(self, spec):
        self.write_spec(spec)
        return run_py("build_figure.py", "--spec", self.spec_path,
                      "--outdir", self.work)

    def check(self, extra=None):
        args = ["--spec", self.spec_path, "--svg", self.svg,
                "--layout", self.layout, "--parsed", self.parsed,
                "--outdir", self.check_dir] + (extra or [])
        return run_py("check_figure.py", *args)


def main():
    results = []

    def record(name, ok, detail=""):
        results.append((name, ok, detail))
        print("[%s] %s %s" % ("PASS" if ok else "FAIL", name, detail))

    tmp = tempfile.mkdtemp(prefix="pmf_selfcheck_")
    try:
        # ---- positive -------------------------------------------------
        fx = Fixture(os.path.join(tmp, "pos"))
        rc, out = fx.build(base_spec())
        rc2, out2 = fx.check()
        rep = json.load(open(os.path.join(fx.check_dir,
                                          "check_report.json"),
                             encoding="utf-8"))
        record("positive passes gate",
               rc == 0 and rc2 == 0 and rep["status"] == "pass",
               "errors=%s" % [e["msg"][:60] for e in rep["errors"]])

        # ---- negatives ------------------------------------------------
        def neg(name, mutate=None, tamper_svg=None, tamper_layout=None,
                expect=""):
            d = os.path.join(tmp, name.replace(" ", "_"))
            f = Fixture(d)
            spec = base_spec()
            if mutate:
                mutate(spec)
            rc, _out = f.build(spec)
            if rc != 0 and not expect:
                record(name, False, "build failed unexpectedly")
                return
            if tamper_svg and os.path.isfile(f.svg):
                with open(f.svg, encoding="utf-8") as fh:
                    s = fh.read()
                s = tamper_svg(s)
                with open(f.svg, "w", encoding="utf-8") as fh:
                    fh.write(s)
            if tamper_layout and os.path.isfile(f.layout):
                lay = json.load(open(f.layout, encoding="utf-8"))
                tamper_layout(lay)
                json.dump(lay, open(f.layout, "w", encoding="utf-8"))
            rc2, out2 = f.check()
            ok = rc2 == 1 and expect in out2
            record(name, ok, "rc=%d expect='%s'" % (rc2, expect))

        neg("bad quote",
            mutate=lambda s: s["entities"][0]["evidence"].update(
                quote="this sentence is not in the source"),
            expect="quote not found")
        neg("missing evidence source",
            mutate=lambda s: s["entities"][1]["evidence"].update(
                source_file=""),
            expect="evidence.source_file missing")
        neg("invalid interaction type",
            mutate=lambda s: s["interactions"][1].update(
                type="magic"),
            expect="invalid type")
        neg("unknown endpoint",
            mutate=lambda s: s["interactions"][1].update(target="ghost"),
            expect="unknown entity")
        neg("duplicate entity id",
            mutate=lambda s: s["entities"].append(
                dict(s["entities"][2])),
            expect="duplicate entity id")
        neg("number not in source",
            mutate=lambda s: s["entities"][5].update(
                data={"value": "9.99", "metric": "log2FC"}),
            expect="not found in source data")
        neg("svg node removed",
            tamper_svg=lambda s: s.replace(
                '<g id="node:ras"', '<g id="nodeX:ras"', 1),
            expect="no node:ras element")
        neg("wrong arrow marker",
            tamper_svg=lambda s: s.replace(
                'data-type="activation"', 'data-type="activation"',
                1) .replace('marker-end="url(#mk-arrow)"',
                            'marker-end="url(#mk-tbar)"', 1),
            expect="must use marker")
        neg("node outside compartment",
            tamper_layout=lambda lay: lay["nodes"]["ras"].update(y=5.0),
            expect="outside its compartment band")
        neg("legend entry removed",
            tamper_svg=lambda s: s.replace(
                '<g id="legend:edge:inhibition">',
                '<g id="legendX:edge:inhibition">', 1),
            expect="absent in SVG")

        # exports: synthetic failed report must be caught
        d = os.path.join(tmp, "export_failed")
        f = Fixture(d)
        f.build(base_spec())
        rep_path = os.path.join(f.work, "export_report.json")
        json.dump({"exports": {"png": {"success": False, "attempts": [
            {"tool": "cairosvg", "ok": False,
             "error": "unavailable"}]}}},
            open(rep_path, "w", encoding="utf-8"))
        rc2, out2 = f.check(extra=["--export-report", rep_path])
        record("export failure caught",
               rc2 == 1 and "export png failed" in out2,
               "rc=%d" % rc2)

        # hyphenation-tolerant quote matching (PDF line breaks)
        d = os.path.join(tmp, "hyphen_ok")
        f = Fixture(d, extra_text="\nDUSP6 de-\nphosphorylates ERK.\n")
        spec = base_spec()
        spec["entities"][8]["evidence"]["quote"] = \
            "DUSP6 dephosphorylates ERK"
        rc, _o = f.build(spec)
        rc2, out2 = f.check()
        record("hyphenated quote passes", rc == 0 and rc2 == 0,
               "rc=%d/%d" % (rc, rc2))

        # numeric format tolerance: '1.50' matches corpus '1.5'
        d = os.path.join(tmp, "num_tol_ok")
        f = Fixture(d)
        spec = base_spec()
        spec["entities"][1]["data"]["value"] = "1.50"
        rc, _o = f.build(spec)
        rc2, out2 = f.check()
        record("number format tolerance passes", rc == 0 and rc2 == 0,
               "rc=%d/%d" % (rc, rc2))

        # boundary-safe numeric match: '2.1' must NOT match corpus '21.5'
        d = os.path.join(tmp, "num_boundary_neg")
        f = Fixture(d, extra_text="\ncontrol value 21.5 units.\n")
        spec = base_spec()
        spec["entities"][1]["data"]["value"] = "2.1"
        rc, _o = f.build(spec)
        rc2, out2 = f.check()
        record("substring number false-pass caught",
               rc2 == 1 and "not found in source data" in out2,
               "rc=%d" % rc2)

        # interaction type aliases normalize with a warning, not an error
        d = os.path.join(tmp, "alias_ok")
        f = Fixture(d)
        spec = base_spec()
        spec["interactions"][1]["type"] = "recruits"
        spec["interactions"][3]["type"] = "phosphorylates"
        rc, _o = f.build(spec)
        rc2, _o2 = f.check()
        warns = json.dumps(json.load(open(
            os.path.join(f.check_dir, "check_report.json"),
            encoding="utf-8")).get("warnings"), ensure_ascii=False)
        record("type aliases normalized (warn not error)",
               rc == 0 and rc2 == 0 and "normalized" in warns,
               "rc=%d/%d" % (rc, rc2))

        # undeclared compartment: band auto-appended, warning recorded
        d = os.path.join(tmp, "comp_auto_ok")
        f = Fixture(d)
        spec = base_spec()
        spec["entities"][8]["compartment"] = "golgi"
        rc, _o = f.build(spec)
        rc2, _o2 = f.check()
        warns = json.dumps(json.load(open(
            os.path.join(f.check_dir, "check_report.json"),
            encoding="utf-8")).get("warnings"), ensure_ascii=False)
        record("undeclared compartment auto-appended",
               rc == 0 and rc2 == 0 and "undeclared compartment" in warns,
               "rc=%d/%d" % (rc, rc2))

        # heuristic draft: mined spec passes the gate verbatim
        d = os.path.join(tmp, "draft_ok")
        f = Fixture(d)
        draft_path = os.path.join(d, "spec_draft.json")
        rcd = subprocess.call(
            [sys.executable, os.path.join(HERE, "draft_spec.py"),
             "--parsed", f.parsed, "--out", draft_path],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        draft = json.load(open(draft_path, encoding="utf-8")) \
            if rcd == 0 else {}
        rc, _o = (1, "") if not draft.get("entities") else f.build(draft)
        rc2, _o2 = (1, "") if rc != 0 else f.check()
        record("heuristic draft passes gate",
               rcd == 0 and rc == 0 and rc2 == 0,
               "rc=%d/%d/%d" % (rcd, rc, rc2))

        # ---- edit mode -------------------------------------------------
        d = os.path.join(tmp, "edit_ok")
        f = Fixture(d)
        f.build(base_spec())
        edits = [{"op": "rename-label", "match": "RAS", "value": "HRAS",
                  "reason": "use approved HGNC symbol"}]
        edits_path = os.path.join(d, "edits.json")
        json.dump(edits, open(edits_path, "w", encoding="utf-8"))
        rc3, out3 = run_py("edit_svg.py", "--source", f.svg, "--edits",
                           edits_path, "--outdir", f.work)
        rec = json.load(open(os.path.join(f.work,
                                          "change_records.json"),
                             encoding="utf-8"))
        record("edit rename applied",
               rc3 == 0 and rec["ops_applied"] == 1
               and rec["structure_preserved"],
               "rc=%d" % rc3)

        rc4, out4 = run_py("edit_svg.py", "--source", f.svg, "--edits",
                           edits_path.replace("edits.json",
                                              "edits_bad.json"),
                           "--outdir", f.work)
        record("edit missing file rejected", rc4 == 2, "rc=%d" % rc4)
        json.dump([{"op": "rename-label", "match": "NO_SUCH_LABEL",
                    "value": "X"}], open(edits_path.replace(
                        "edits.json", "edits_nomatch.json"), "w",
                        encoding="utf-8"))
        rc5, out5 = run_py("edit_svg.py", "--source", f.svg, "--edits",
                           edits_path.replace("edits.json",
                                              "edits_nomatch.json"),
                           "--outdir", f.work)
        record("edit unmatched op rejected",
               rc5 == 1 and "not applied" in out5, "rc=%d" % rc5)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    n_fail = sum(1 for _n, ok, _d in results if not ok)
    print("selfcheck: %d/%d green" % (len(results) - n_fail,
                                      len(results)))
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
