#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Heuristic spec drafter: mines the parsed corpus for a FIRST-DRAFT
mechanism_spec.json.

Two purposes:
  1. accelerate the agent - review and correct a draft instead of writing
     from scratch;
  2. fallback - if the budget runs out before a curated spec exists, the
     draft (clearly marked) still yields a complete, evidence-quoting
     deliverable. Every quote is copied verbatim from the corpus, so the
     verification gate applies to drafts exactly as to curated specs.

Heuristics are conservative:
  - entities: ALL-CAPS tokens (2-8 chars, gene/protein-like) and
    Capitalized tokens adjacent to role words (receptor/complex/kinase);
  - interactions: only sentences containing exactly two known entities
    and one trigger verb from the alias table; sentences with negation
    near the verb are skipped;
  - everything the drafter cannot decide is left for the agent review.

Usage:
  python draft_spec.py --parsed /app/work/parsed --out /app/work/spec_draft.json
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (EDGE_TYPE_ALIASES, eprint, norm_text, read_json,
                    read_text, write_json)

CAPS_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,7}\b")
ROLE_RE = re.compile(r"\b([A-Z][A-Za-z0-9]{1,20})\s+"
                     r"(receptor|complex|kinase|channel|enzyme|factor)\b")
STOP_TOKENS = {"THE", "AND", "FOR", "WITH", "THIS", "THAT", "FROM",
               "INTO", "ARE", "WAS", "WERE", "HAS", "HAVE", "HAD",
               "NOT", "BUT", "ITS", "VIA", "DNA", "RNA", "ATP", "ADP",
               "NAD", "PAGE", "FIG", "ET", "AL", "VS", "IN", "ON", "OF",
               "TO", "BY", "AT", "AS", "IS", "IT", "OR", "AN", "A", "WE"}
NEG_RE = re.compile(r"\b(not|no|never|without|fail\w*|lack\w*|neither|"
                    r"unable|doesn'?t|don'?t|didn'?t|cannot|can'?t)\b",
                    re.IGNORECASE)
VERB_TO_TYPE = {}
for alias, canon in EDGE_TYPE_ALIASES.items():
    VERB_TO_TYPE.setdefault(alias, canon)
VERB_RE = re.compile(r"\b(%s)\w*\b" % "|".join(
    sorted((re.escape(v) for v in VERB_TO_TYPE), key=len, reverse=True)),
    re.IGNORECASE)
COMPARTMENT_HINTS = [
    ("nucleus", ("nucleus", "nuclear", "transcription")),
    ("cytoplasm", ("cytoplasm", "cytosol", "cytosolic")),
    ("plasma_membrane", ("membrane", "cell surface", "receptor")),
    ("extracellular", ("extracellular", "secreted", "ligand", "serum")),
]


def sentences(text):
    for s in re.split(r"(?<=[.!?。！？])\s+", text):
        s = s.strip()
        if 20 <= len(s) <= 600:
            yield s


def guess_compartment(token, sentence):
    low = sentence.lower()
    for comp, hints in COMPARTMENT_HINTS:
        for h in hints:
            if h in low:
                return comp, h
    return "cytoplasm", None


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--parsed", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-entities", type=int, default=25)
    ap.add_argument("--max-edges", type=int, default=30)
    args = ap.parse_args(argv)

    mats = read_json(os.path.join(args.parsed, "materials.json"),
                     default=[]) or []
    sources = []  # (basename, text)
    for m in mats:
        p = m.get("extracted_to")
        if p and os.path.isfile(p) and m.get("role") in (
                "mechanism_source_pdf", "mechanism_source_text",
                "case", "workorder"):
            sources.append((os.path.basename(m.get("path") or p),
                            read_text(p, default="")))
    if not sources:
        eprint("[draft] no extracted sources found in %s" % args.parsed)
        return 2

    entities = {}
    edges = []
    ent_of_token = {}
    for base, text in sources:
        for sent in sentences(norm_text(text)):
            toks = [t for t in CAPS_RE.findall(sent)
                    if t not in STOP_TOKENS]
            for m in ROLE_RE.finditer(sent):
                toks.append(m.group(1))
            seen_here = []
            for t in toks:
                if t not in entities and len(entities) < args.max_entities:
                    eid = re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")
                    if not eid or eid in {e["id"]
                                          for e in entities.values()}:
                        continue
                    comp, hint = guess_compartment(t, sent)
                    entities[t] = {
                        "id": eid, "label": t,
                        "type": ("complex" if "complex" in sent.lower()
                                 else "protein"),
                        "compartment": comp,
                        "evidence": {"source_file": base,
                                     "locator": "draft:auto",
                                     "quote": sent[:240]},
                        "evidence_status": "material",
                        "_draft": True}
                if t in entities and t not in seen_here:
                    seen_here.append(t)
            # interactions: exactly two entities + one trigger verb,
            # no negation in the sentence
            if len(seen_here) == 2 and len(edges) < args.max_edges:
                vm = VERB_RE.search(sent)
                if vm and not NEG_RE.search(sent):
                    verb = vm.group(1).lower()
                    typ = VERB_TO_TYPE.get(verb)
                    if typ:
                        src, tgt = seen_here[0], seen_here[1]
                        edges.append({
                            "id": "e%d" % (len(edges) + 1),
                            "source": entities[src]["id"],
                            "target": entities[tgt]["id"],
                            "type": typ,
                            "strength": "moderate",
                            "evidence": {"source_file": base,
                                         "locator": "draft:auto",
                                         "quote": sent[:240]},
                            "_draft": True})

    comps = []
    seen_comps = []
    for e in entities.values():
        if e["compartment"] not in seen_comps:
            seen_comps.append(e["compartment"])
    order = ["extracellular", "plasma_membrane", "cytoplasm", "nucleus"]
    seen_comps.sort(key=lambda c: order.index(c) if c in order else 99)
    for c in seen_comps:
        comps.append({"id": c, "label": c.replace("_", " ").title(),
                      "kind": "membrane" if "membrane" in c else "space"})

    spec = {
        "title": "DRAFT pathway figure (agent review required)",
        "canvas": {"width": 980,
                   "font_family": "Arial, Helvetica, sans-serif"},
        "compartments": comps,
        "entities": list(entities.values()),
        "interactions": edges,
        "encoding": {},
        "notes": "AUTO-DRAFT from heuristic mining of parsed sources; "
                 "agent MUST review/correct every entity and edge before "
                 "final delivery; negation sentences were skipped "
                 "conservatively; entity types default to protein",
    }
    write_json(args.out, spec)
    eprint("[draft] entities=%d edges=%d comps=%d -> %s"
           % (len(entities), len(edges), len(comps), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
