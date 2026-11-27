#!/usr/bin/env python3
"""Fill the missing MPN / Manufacturer fields on the six Phoenix terminals and L2.

Root cause of the blank BOM lines: the fields were never set in the schematic,
so Pcbnew had nothing to carry over. Fix both files, board and schematic.
"""
import pathlib
import re
import sys
import uuid

HERE = pathlib.Path(__file__).resolve().parent
PCB = HERE / "Lamoka1-half.kicad_pcb"
SCHS = sorted(HERE.glob("*.kicad_sch"))

FIELDS = {
    **{f"J{n}": ("1733570", "Phoenix Contact") for n in range(7, 13)},
    "L2": ("MPL-AY1265-1R8", "Monolithic Power Systems (MPS)"),
}

BOARD_TPL = (
    '\t\t(property "{name}" "{value}"\n'
    "\t\t\t(at 0 0 0)\n"
    "\t\t\t(hide yes)\n"
    '\t\t\t(layer "F.Fab")\n'
    '\t\t\t(uuid "{uid}")\n'
    "\t\t\t(effects\n"
    "\t\t\t\t(font\n"
    "\t\t\t\t\t(size 1 1)\n"
    "\t\t\t\t\t(thickness 0.15)\n"
    "\t\t\t\t)\n"
    "\t\t\t)\n"
    "\t\t)"
)
SCH_TPL = (
    '\t\t(property "{name}" "{value}"\n'
    "\t\t\t(at 0 0 0)\n"
    "\t\t\t(hide yes)\n"
    "\t\t\t(show_name no)\n"
    "\t\t\t(do_not_autoplace no)\n"
    "\t\t\t(effects\n"
    "\t\t\t\t(font\n"
    "\t\t\t\t\t(size 1.27 1.27)\n"
    "\t\t\t\t)\n"
    "\t\t\t)\n"
    "\t\t)"
)


def objects(text, token):
    """Yield (start, end) of every paren-balanced block beginning with token."""
    i = 0
    while True:
        j = text.find(token, i)
        if j < 0:
            return
        k = text.index("(", j)
        depth = 0
        for x in range(k, len(text)):
            c = text[x]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    yield j, x + 1
                    i = x + 1
                    break
        else:
            return


def ref_of(block):
    m = re.search(r'\(property "Reference" "([^"]+)"', block)
    return m.group(1) if m else None


def has_prop(block, name):
    return re.search(rf'\(property "{re.escape(name)}"', block) is not None


def insert_after_description(block, addition):
    m = re.search(r'\(property "Description"', block)
    if not m:
        return None
    start = block.index("(", m.start())
    depth = 0
    for x in range(start, len(block)):
        if block[x] == "(":
            depth += 1
        elif block[x] == ")":
            depth -= 1
            if depth == 0:
                return block[: x + 1] + "\n" + addition + block[x + 1 :]
    return None


def patch(path, token, tpl, counters):
    text = path.read_text(encoding="utf-8")
    spans = [(s, e) for s, e in objects(text, token) if ref_of(text[s:e]) in FIELDS]
    if not spans:
        return text, 0
    out = []
    last = 0
    added = 0
    for s, e in spans:
        blk = text[s:e]
        ref = ref_of(blk)
        mpn, mfr = FIELDS[ref]
        add = ""
        for name, value in (("MPN", mpn), ("Manufacturer", mfr)):
            if not has_prop(blk, name):
                add += tpl.format(name=name, value=value, uid=uuid.uuid4())
        if add:
            new = insert_after_description(blk, add)
            if new is None:
                print(f"  !! {path.name} {ref}: no Description field, skipped")
                continue
            blk = new
            added += 1
            counters[ref] = counters.get(ref, 0) + 1
        out.append(text[last:s])
        out.append(blk)
        last = e
    out.append(text[last:])
    return "".join(out), added


counters = {}
for f in [PCB] + SCHS:
    token = "\n\t(footprint " if f == PCB else "\n\t(symbol"
    tpl = BOARD_TPL if f == PCB else SCH_TPL
    new, n = patch(f, token, tpl, counters)
    if n:
        f.write_text(new, encoding="utf-8")
    print(f"{f.name}: {n} part(s) patched")

missing = [r for r in FIELDS if r not in counters]
print("patched refs:", sorted(counters))
print("untouched:", missing if missing else "none")
sys.exit(0 if not missing else 1)
