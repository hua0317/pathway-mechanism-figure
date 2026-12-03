#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared helpers for the pathway-mechanism-figure skill scripts.

Stdlib only. All scripts read and write UTF-8 JSON so that results stay
reviewable and diff-able.
"""
import datetime
import io
import json
import os
import re
import sys

# Force UTF-8 on stdout/stderr so Chinese text survives any console codepage.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def eprint(*args):
    print(*args, file=sys.stderr)


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def read_json(path, default=None):
    try:
        with io.open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception as exc:
        eprint("[common] cannot read %s: %s" % (path, exc))
        return default


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with io.open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_text(path, default=""):
    try:
        with io.open(path, "r", encoding="utf-8-sig") as f:
            return f.read()
    except Exception as exc:
        eprint("[common] cannot read %s: %s" % (path, exc))
        return default


def norm_ws(text):
    """Collapse all whitespace runs to a single space (quote matching)."""
    return " ".join((text or "").split())


LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl",
             "\ufb03": "ffi", "\ufb04": "ffl",
             "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
             "\u2013": "-", "\u2014": "-"}


def norm_text(text):
    """Whitespace + ligature + smart-quote normalization for robust
    verbatim matching against PDF-extracted text."""
    t = text or ""
    for k, v in LIGATURES.items():
        t = t.replace(k, v)
    return norm_ws(t)


def dehyph(text):
    """Remove soft line-break hyphens introduced by PDF extraction
    ('phosphoryla- tion' -> 'phosphorylation'). Only fires between two
    ASCII letters, so 'NF-kB' and ' word - word ' stay intact."""
    return re.sub(r"(?<=[A-Za-z])-\s+(?=[A-Za-z])", "", text)


NUM_TOKEN_RE = re.compile(r"-?\d+\.?\d*(?:[eE][+-]?\d+)?")

EDGE_TYPE_ALIASES = {
    "activate": "activation", "activates": "activation",
    "activated_by": "activation", "stimulates": "activation",
    "promotes": "activation", "induces": "activation",
    "inhibit": "inhibition", "inhibits": "inhibition",
    "inhibited_by": "inhibition", "represses": "inhibition",
    "suppresses": "inhibition", "blocks": "inhibition",
    "bind": "binding", "binds": "binding", "associates": "binding",
    "association": "binding", "recruits": "binding",
    "recruitment": "binding", "complex_formation": "binding",
    "sequesters": "binding", "sequestration": "binding",
    "modifies": "modification", "phosphorylates": "modification",
    "phosphorylation": "modification", "ubiquitinates": "modification",
    "ubiquitination": "modification", "deubiquitinates": "modification",
    "deubiquitination": "modification", "acetylates": "modification",
    "degrades": "modification", "degradation": "modification",
    "cleaves": "modification", "translocates": "transport",
    "translocation": "transport", "transports": "transport",
    "imports": "transport", "exports": "transport",
    "secretion": "transport", "secretes": "transport",
    "internalization": "transport",
}


def norm_edge_type(t):
    """Return (canonical_type, was_alias). Unknown types pass through
    unchanged so the caller can still reject them."""
    c = str(t or "").strip().lower()
    if c in EDGE_TYPE_ALIASES:
        return EDGE_TYPE_ALIASES[c], True
    return c, False


def number_in_text(value, normalized_text):
    """Boundary-safe numeric match: '1.5' matches '1.50' or '1.5' but
    not '21.5'; falls back to substring for non-numeric values."""
    s = str(value).strip()
    if not s:
        return False
    try:
        target = float(s)
    except ValueError:
        return s in normalized_text
    for tok in NUM_TOKEN_RE.findall(normalized_text or ""):
        try:
            if abs(float(tok) - target) < 1e-9:
                return True
        except ValueError:
            continue
    return False
