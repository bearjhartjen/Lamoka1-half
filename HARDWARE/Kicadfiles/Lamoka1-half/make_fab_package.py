#!/usr/bin/env python3
"""Build the PCBWay fab package for Lamoka1-half, in the DEV-Brain layout.

Same shape as HARDWARE/Lamoka1-DEV-Brain fab files/:

    Lamoka1-half fab files/
        Lamoka1-half BOM.csv
        Lamoka1-half Pick and Place.csv
        Lamoka1-half Pick and Place top.csv
        Lamoka1-half Pick and Place bottom.csv
        Lamoka1-half Schematic.pdf
        Lamoka1-half/                  <- gerbers, drill, map, reports
        PCBway files/                  <- order paperwork (untouched)

The BOM comes from the board, one MPN per row, so refs can never be matched to
the wrong part.  Package wording reuses the BOM PCBWay already accepted where
the MPN is unchanged, so the new file reads like the old one.

Usage:  python3 make_fab_package.py [--check]
"""
import argparse
import csv
import re
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent.parent
PCB = HERE / "Lamoka1-half.kicad_pcb"
SCH = HERE / "Lamoka1-half.kicad_sch"
FAB = PROJECT / "HARDWARE" / "Lamoka1-half fab files"
GERB_DIR = FAB / "Lamoka1-half"
OLD_BOM = FAB / "Lamoka1-2_PCBWay_Turnkey_2026-10-29" / "BOM_Lamoka1-half_turnkey_FIXED.csv"

BOARD = "Lamoka1-half"
NO_PART = {"H1", "H2", "NT1", "J4", "J6"}

# Packages for parts introduced after the last accepted BOM.
NEW_PACKAGE = {
    "1733570": "5.08 mm pitch, 2 pin",
    "MPL-AY1265-1R8": "13.5 x 12.6 mm",
    "CSD17304Q3": "VSON-8 (DQG)",
}
GENERIC_DESC = {"unpolarized capacitor", "resistor", "capacitor", "inductor",
                "diode", "led", ""}

GERBER_LAYERS = "F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"


def die(msg: str) -> None:
    print("FAIL:", msg)
    sys.exit(1)


def blocks(text: str, token: str):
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


def board_parts() -> dict:
    text = PCB.read_text(encoding="utf-8", errors="replace")
    parts = {}
    for s, e in blocks(text, "\n\t(footprint "):
        blk = text[s:e]

        def prop(name):
            m = re.search(rf'\(property "{re.escape(name)}" "([^"]*)"', blk)
            return m.group(1).strip() if m else ""

        ref = prop("Reference")
        if not ref or ref.startswith("G"):
            continue
        mfp = re.search(r'\(footprint "([^"]+)"', blk)
        parts[ref] = {
            "value": prop("Value"),
            "footprint": mfp.group(1).split(":")[-1] if mfp else "",
            "mpn": prop("MPN"),
            "mfr": prop("Manufacturer"),
            "desc": prop("Description"),
            "tht": re.search(r'\(pad "[^"]*" thru_hole', blk) is not None,
        }
    return parts


def natural(ref: str):
    m = re.match(r"([A-Za-z]+)(\d+)", ref)
    return (m.group(1), int(m.group(2))) if m else (ref, 0)


def accepted_packages() -> dict:
    if not OLD_BOM.is_file():
        return {}
    out = {}
    with OLD_BOM.open(newline="", encoding="utf-8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            mpn = row["Manufacturer Part Number"].strip()
            if mpn and row["Package"].strip():
                out.setdefault(mpn, row["Package"].strip())
    out.update(NEW_PACKAGE)
    return out


def run(cmd) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        die(f"{cmd[1]} {cmd[2]} failed: {r.stderr.strip()[:300]}")


def gerbers() -> None:
    GERB_DIR.mkdir(parents=True, exist_ok=True)
    for f in GERB_DIR.glob("*"):
        if f.is_file():
            f.unlink()
    run(["kicad-cli", "pcb", "export", "gerbers", "--no-protel-ext",
         "--layers", GERBER_LAYERS, "-o", str(GERB_DIR) + "/", str(PCB)])
    run(["kicad-cli", "pcb", "export", "drill", "--format", "excellon",
         "--excellon-units", "mm", "--generate-map", "--map-format", "gerberx2",
         "--generate-report", "-o", str(GERB_DIR) + "/", str(PCB)])


def pick_and_place(orderable: dict) -> None:
    tmp = FAB / "_pos_tmp"
    tmp.mkdir(exist_ok=True)
    outs = {"both": "Pick and Place", "front": "Pick and Place top", "back": "Pick and Place bottom"}
    for side, label in outs.items():
        raw = tmp / f"{side}.csv"
        run(["kicad-cli", "pcb", "export", "pos", "--format", "csv", "--units", "mm",
             "--side", side, "-o", str(raw), str(PCB)])
        with raw.open(newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh)
            rows = [next(reader)] + [r for r in reader if r and r[0] in orderable]
        with (FAB / f"{BOARD} {label}.csv").open("w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(rows)
        raw.unlink()
    tmp.rmdir()


def bom(orderable: dict, packages: dict) -> None:
    groups = {}
    for ref, p in orderable.items():
        groups.setdefault((p["mpn"], p["value"], p["footprint"]), []).append(ref)

    path = FAB / f"{BOARD} BOM.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["Line #", "Quantity Per Board", "Reference Designator", "Part Number",
                    "Part Description", "Package", "Type", "Manufacturer",
                    "Manufacturer Part Number"])
        ordered = sorted(groups.items(), key=lambda kv: natural(sorted(kv[1], key=natural)[0]))
        for n, ((mpn, value, fp), refs) in enumerate(ordered, 1):
            refs = sorted(refs, key=natural)
            pkg = packages.get(mpn, fp)
            desc = orderable[refs[0]]["desc"]
            label = f"{value}, {pkg}" if desc.lower() in GENERIC_DESC else f"{value}, {desc}"
            w.writerow([n, len(refs), ",".join(refs), mpn, label, pkg,
                        "THT" if orderable[refs[0]]["tht"] else "SMT",
                        orderable[refs[0]]["mfr"], mpn])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="verify only, write nothing")
    args = ap.parse_args()

    parts = board_parts()
    orderable = {r: p for r, p in parts.items() if r not in NO_PART}
    bad = [r for r, p in orderable.items() if not p["mpn"] or not p["mfr"]]
    if bad:
        die("no MPN/Manufacturer on: " + ", ".join(sorted(bad, key=natural)))

    if args.check:
        # The gerbers may be shipped as the folder or as the zip built from it.
        zip_path = FAB / f"{BOARD}-gerbers.zip"
        gerber_ok = all((GERB_DIR / n).is_file() for n in (
            f"{BOARD}-F_Cu.gbr", f"{BOARD}-B_Cu.gbr", f"{BOARD}-Edge_Cuts.gbr",
            f"{BOARD}-job.gbrjob", f"{BOARD}.drl"))
        if not gerber_ok and zip_path.is_file():
            with zipfile.ZipFile(zip_path) as z:
                names = {Path(n).name for n in z.namelist()}
            gerber_ok = all(n in names for n in (
                f"{BOARD}-F_Cu.gbr", f"{BOARD}-B_Cu.gbr", f"{BOARD}-Edge_Cuts.gbr",
                f"{BOARD}-job.gbrjob", f"{BOARD}.drl"))
        missing = [str(p.relative_to(FAB)) for p in (
            FAB / f"{BOARD} BOM.csv",
            FAB / f"{BOARD} Pick and Place.csv",
            FAB / f"{BOARD} Pick and Place top.csv",
            FAB / f"{BOARD} Pick and Place bottom.csv",
            FAB / f"{BOARD} Schematic.pdf",
        ) if not p.is_file()]
        if missing:
            die("missing: " + ", ".join(missing))
        if not gerber_ok:
            die("no gerbers in folder or zip")
        print(f"check passed: {len(orderable)} parts, package complete")
        return

    packages = accepted_packages()
    FAB.mkdir(parents=True, exist_ok=True)
    gerbers()
    run(["kicad-cli", "sch", "export", "pdf", "-o", str(FAB / f"{BOARD} Schematic.pdf"), str(SCH)])
    bom(orderable, packages)
    pick_and_place(orderable)

    # ---- self-check --------------------------------------------------------
    problems = []
    with (FAB / f"{BOARD} BOM.csv").open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    bom_refs = {r for row in rows for r in row["Reference Designator"].split(",")}
    qty = sum(int(r["Quantity Per Board"]) for r in rows)
    cpl_refs = {}
    for label in ("", " top", " bottom"):
        with (FAB / f"{BOARD} Pick and Place{label}.csv").open(newline="", encoding="utf-8") as fh:
            refs = {row["Ref"] for row in csv.DictReader(fh)}
        cpl_refs[label or "both"] = refs
    if bom_refs != set(orderable):
        problems.append("BOM refs differ from board")
    if qty != len(orderable):
        problems.append(f"BOM qty {qty} != parts {len(orderable)}")
    if cpl_refs["both"] != set(orderable):
        problems.append("combined PnP refs differ from board")
    if cpl_refs[" top"] | cpl_refs[" bottom"] != set(orderable):
        problems.append("top+bottom PnP do not cover the board")
    if cpl_refs[" top"] & cpl_refs[" bottom"]:
        problems.append("a part appears on both PnP sides")
    gfiles = sorted(p.name for p in GERB_DIR.iterdir())
    for need in (f"{BOARD}-F_Cu.gbr", f"{BOARD}-B_Cu.gbr", f"{BOARD}-F_Mask.gbr",
                 f"{BOARD}-B_Mask.gbr", f"{BOARD}-F_Silkscreen.gbr",
                 f"{BOARD}-B_Silkscreen.gbr", f"{BOARD}-Edge_Cuts.gbr",
                 f"{BOARD}-job.gbrjob", f"{BOARD}.drl", f"{BOARD}-drill.rpt",
                 f"{BOARD}-drl_map.gbr"):
        if need not in gfiles:
            problems.append("missing " + need)

    print(f"package: {FAB}")
    print(f"  parts        {len(orderable)}  (no part: {', '.join(sorted(NO_PART))})")
    print(f"  BOM rows     {len(rows)}")
    print(f"  PnP          {len(cpl_refs[' top'])} top / {len(cpl_refs[' bottom'])} bottom")
    print(f"  gerber dir   {len(gfiles)} files")
    if problems:
        die("; ".join(problems))
    print("PASS: BOM, PnP and gerbers all describe the same revision")


if __name__ == "__main__":
    main()
