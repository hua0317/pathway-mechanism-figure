#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Edit round-trip proof on a COPY of the figure.

The task judges "can someone open the source, change one label and
re-export". This script proves it at runtime without touching the
deliverable: copy figure.svg, rename-label one node to a probe string
through edit_svg.py, confirm the text actually changed, re-export a PNG
through the normal export chain, pixel-check it, and write
editability_proof.json. Never fatal: a failed proof is recorded with
status and reason (exit 0) so the gate/pipeline decides how to weigh it.

Usage:
  python prove_editability.py --svg /app/work/figure/figure.svg \
      --spec /app/work/mechanism_spec.json --outdir /app/work/figure
"""
import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import eprint, now_iso, read_json, read_text, write_json

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv):
    ap = argparse.ArgumentParser()