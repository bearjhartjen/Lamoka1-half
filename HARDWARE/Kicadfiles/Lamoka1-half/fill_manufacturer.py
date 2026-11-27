#!/usr/bin/env python3
"""Backfill the blank Manufacturer fields from the BOM PCBWay already accepted.

The board shipped a complete MPN set but an almost entirely blank Manufacturer
column, so every hand-made BOM had to be re-typed.  The Oct-29 BOM carries a
curated MPN -> manufacturer map; copy it into the board and the schematic once.
"""
import csv
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent.parent.parent
OLD_BOM = PROJECT / "HARDWARE" / "Lamoka1-half fab files" / \
    "Lamoka1-2_PCBWay_Turnkey_2026-10-29" / "BOM_Lamoka1-half_turnkey_FIXED.csv"
NO_PART = {"H1", "H2", "NT1", "J4", "J6"}

# Parts introduced by the Nov cost-savings revision, after the Oct-29 BOM was
# curated.  Add new MPNs here rather than editing the board by hand.
EXTRA = {
    "CSD17304Q3": "Texas Instruments",
}


def map_from_bom() -> dict:
    out = {}
    with OLD_BOM.open(newline="", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            mpn = row["Manufacturer Part Number"].strip()
            mfr = row["Manufacturer"].strip()
            if mpn and mfr:
                out.setdefault(mpn, mfr)
    for mpn, mfr in EXTRA.items():
        out.setdefault(mpn, mfr)
    return out


def blocks(text, token):
    i = 0
    while True:
        j = text.find(token, i)
        if j < 0:
            return
        k = text.index("(", j)
        depth = 0
        for x in range(k, len(text)):
            if text[x] == "(":
                depth += 1
            elif text[x] == ")":
                depth -= 1
                if depth == 0:
                    yield j, x + 1
                    i = x + 1
                    break
        else:
            return


def patch(path, token, table, stats):
    text = path.read_text(encoding="utf-8")
    out, last, changed = [], 0, 0
    for s, e in blocks(text, token):
        blk = text[s:e]
        ref = re.search(r'\(property "Reference" "([^"]+)"', blk)
        if not ref:
            continue
        ref = ref.group(1)
        if ref.startswith("G") or ref in NO_PART:
            continue
        mpn = re.search(r'\(property "MPN" "([^"]*)"', blk)
        mfr = re.search(r'\(property "Manufacturer" "([^"]*)"', blk)
        if not mpn or not mfr or mfr.group(1).strip():
            continue
        name = table.get(mpn.group(1).strip())
        if not name:
            stats["unknown"].add(ref)
            continue
        new = blk[: mfr.start()] + f'(property "Manufacturer" "{name}"' + blk[mfr.end():]
        out.append(text[last:s])
        out.append(new)
        last = e
        changed += 1
    out.append(text[last:])
    if changed:
        path.write_text("".join(out), encoding="utf-8")
    return changed


def main() -> None:
    table = map_from_bom()
    stats = {"unknown": set()}
    files = [HERE / "Lamoka1-half.kicad_pcb"] + sorted(HERE.glob("*.kicad_sch"))
    total = 0
    for f in files:
        token = "\n\t(footprint " if f.suffix == ".kicad_pcb" else "\n\t(symbol"
        n = patch(f, token, table, stats)
        total += n
        print(f"{f.name}: {n} manufacturer field(s) filled")

    # verify
    text = (HERE / "Lamoka1-half.kicad_pcb").read_text(encoding="utf-8", errors="replace")
    blank = []
    for s, e in blocks(text, "\n\t(footprint "):
        blk = text[s:e]
        ref = re.search(r'\(property "Reference" "([^"]+)"', blk)
        if not ref:
            continue
        ref = ref.group(1)
        if ref.startswith("G") or ref in NO_PART:
            continue
        mfr = re.search(r'\(property "Manufacturer" "([^"]*)"', blk)
        if not mfr or not mfr.group(1).strip():
            blank.append(ref)
    print("board blanks left:", blank or "none")
    print("unknown MPNs:", sorted(stats["unknown"]) or "none")
    sys.exit(0 if not blank else 1)


if __name__ == "__main__":
    main()
