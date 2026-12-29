"""Cable schedule, material take-off and wiring diagrams from the loop data.

A cable exists because a signal runs through it: numbers, types and ends come
from the loop data. Length, route, size and glands are the engineer's; give the
edited schedule back with --cables to keep them. See CABLES.md.
"""
import csv
import math
import os
import re
from collections import defaultdict

from loop_diagram import BLUE, DASH, GREY, NAVY, OPEN, opened
from vector import Page, write_pdf

INPUT = ["size", "route", "length_m", "gland_from", "gland_to", "drum", "remarks"]
COLS = ["cable_no", "category", "type", "from", "to", "system", "is_circuit", "signal_types", "signals", "capacity",
        "used", "spare"] + INPUT
CATEGORY = ("Field", "Multicable", "System")
CHECKS = {
    "C22": ("Every signal runs in numbered cables with type and length", "Project"),
    "C23": ("One cable number is one cable: same type and ends, enough pairs", "Project"),
    "C24": ("Cable schedule and loop data hold the same cables", "Project")}


def capacity(kind):
    """'16 pair, screened' -> (16, 'pair'); '8 core' -> (8, 'core')"""
    m = re.search(r"(\d+)\s*(?:x\s*)?(pair|core)", str(kind).lower())
    return (int(m.group(1)), m.group(2)) if m else (None, "pair")


def ends(r, cat, motor):
    if cat == "Field":
        return ("MCC " if motor else "") + r["instrument_tag"], r["ts_no"] if motor else r["jb_no"]
    if cat == "Multicable":
        return r["jb_no"], r["ts_no"]
    return r["ts_no"], r["cabinet"]


def read(path):
    if path.lower().endswith(".csv"):
        with open(path, newline="", encoding="utf-8-sig") as fh:
            txt = fh.read()
        head = txt.split("\n", 1)[0]
        raw = list(csv.reader(txt.splitlines(), delimiter=";" if head.count(";") > head.count(",") else ","))
    else:
        from openpyxl import load_workbook
        raw = []
        for ws in load_workbook(path, data_only=True).worksheets:
            raw = [["" if v is None else v for v in r] for r in ws.iter_rows(values_only=True)]
            if any("cable_no" in r and "length_m" in r for r in raw[:12]):
                break
    at = next((i for i, r in enumerate(raw[:12]) if "cable_no" in r and "length_m" in r), None)
    if at is None:
        raise SystemExit(f"{path}: not a cable schedule (no row with the field names)")
    head, rows = [str(h).strip() for h in raw[at]], []
    for r in raw[at + 1:]:
        d = dict(dict.fromkeys(COLS, ""), **{h: str(v).strip() for h, v in zip(head, r) if h in COLS})
        if d["cable_no"] and d["cable_no"] != "Cable no.":
            rows.append(d)
    return rows


def number(v):
    """Length in metres, or None. A comma may be the decimal sign."""
    try:
        x = float(str(v).strip().replace(",", "."))
    except ValueError:
        return None
    return x if x > 0 and math.isfinite(x) else None


def build(loops, cfg, old_path=None):
    F = []
    say = lambda c, sev, item, text: F.append((c, sev, item, text))
    motor = {s["io_tag"]: x["motor"] for x in loops["loops"] for s in x["signals"]}
    got, missing = defaultdict(list), defaultdict(list)
    for r in loops["data"]:
        for cat, no in zip(CATEGORY, ("field_cable", "multicable", "system_cable")):
            if cat == "Multicable" and motor[r["io_tag"]]:
                continue                                 # straight from the MCC to the marshalling cabinet
            (got[(cat, r[no])] if not opened(r[no]) else missing[cat]).append(r)
    for cat, rs in missing.items():
        tags = [r["io_tag"] for r in rs]
        say("C22", "Warning", f"{cat} cables" if cat != "Multicable" else "Multicables", f"{len(tags)} signal(s) without a cable number: "
            + ", ".join(tags[:6]) + (", ..." if len(tags) > 6 else ""))
    old = {(o["category"], o["cable_no"]): o for o in read(old_path)} if old_path else {}
    pct = cfg["cables"]["spare_pair_percent"]
    seen = defaultdict(set)
    rows = []
    for (cat, no), rs in sorted(got.items(), key=lambda t: (CATEGORY.index(t[0][0]), t[0][1])):
        no = str(no)
        seen[no].add(cat)
        tcol = {"Field": "field_cable_type", "Multicable": "multicable_type"}.get(cat)
        kinds = sorted({str(r[tcol]) for r in rs if not opened(r[tcol])}) if tcol else []
        E = [ends(r, cat, motor[r["io_tag"]]) for r in rs]
        a, b = ([x for x in dict.fromkeys(str(e[k]) for e in E) if x] for k in (0, 1))
        row = dict.fromkeys(COLS, "")
        o = old.pop((cat, no), None)
        if o:
            row.update({k: o[k] for k in INPUT})
        if not kinds and o and o["type"]:
            kinds = [o["type"]]                          # a system cable has no type in the loop data
        cap, unit = capacity(kinds[0] if kinds else "")
        need = len(rs) if unit == "pair" else 2 * len(rs)
        row.update({"cable_no": no, "category": cat, "type": "; ".join(kinds), "from": "; ".join(a), "to": "; ".join(b),
                    "system": "; ".join(sorted({r["system"] for r in rs})),
                    "is_circuit": "safe side" if cat == "System" and any(r["is_circuit"] != "non-IS" for r in rs)
                    else "; ".join(sorted({r["is_circuit"] for r in rs})),
                    "signal_types": ", ".join(sorted({r["signal_type"] for r in rs})),
                    "signals": ", ".join(r["io_tag"] for r in rs), "capacity": f"{cap} {unit}" if cap else "",
                    "used": need, "spare": cap - need if cap else ""})
        rows.append(row)
        if len(kinds) > 1:
            say("C23", "Error", no, "one cable number with different types: " + "; ".join(kinds))
        if len(b) > 1 and cat != "System":
            say("C23", "Error", no, f"one cable number ends at {' and '.join(b)}")
        if len(a) > 1 and cat != "System":
            say("C23", "Error", no, f"one cable number starts at {' and '.join(a)}")
        if cap and need > cap:
            say("C23", "Error", no, f"{need} {unit}s used, the cable has {cap}")
        elif cap and cat == "Multicable" and cap - need < math.ceil(need * pct / 100 - 1e-9):
            say("C23", "Warning", no, f"{cap - need} spare pairs on {need} used: {pct} % asked")
        if cat == "Multicable" and unit == "pair" and cap:
            for r in rs:
                if str(r["pair"]).isdigit() and not 1 <= int(r["pair"]) <= cap:
                    say("C23", "Error", no, f"{r['io_tag']} is on pair {r['pair']}, the cable has {cap}")
        kindof = {r["signal_type"][0] for r in rs}
        if cat == "Multicable" and len(kindof) > 1:
            say("C23", "Warning", no, "analogue and digital signals in one multicable")
        miss = [w for w, k in (("type", "type"), ("from", "from"), ("to", "to")) if opened(row[k])]
        if number(row["length_m"]) is None:
            miss.append("length" if opened(row["length_m"]) else f"length ('{row['length_m']}' is not a length)")
        if miss:
            say("C22", "Warning", no, "open: " + ", ".join(miss))
        if old_path and not o:
            say("C24", "Info", no, "new cable: length and route to be filled in")
    for no, cats in seen.items():
        if len(cats) > 1:
            say("C23", "Error", no, f"number used for a {' and a '.join(sorted(c.lower() for c in cats))} cable")
    for (cat, no), o in old.items():
        say("C24", "Warning", no, "no longer in the loop data: removed from the schedule"
            + (f" ({o['length_m']} m)" if o["length_m"] else ""))
    return {"rows": rows, "takeoff": takeoff(rows, cfg)}, F


def takeoff(rows, cfg):
    more = cfg["cables"]["length_allowance_percent"]
    t = defaultdict(lambda: {"cables": 0, "length": 0.0, "open": 0, "glands": 0})
    for r in rows:
        k = (r["type"] or "type open", r["size"])
        t[k]["cables"] += 1
        t[k]["glands"] += 0 if r["category"] == "System" else 2
        n = number(r["length_m"])
        t[k]["length"] += n or 0
        t[k]["open"] += n is None
    return [{"type": k[0], "size": k[1], "cables": v["cables"], "length": round(v["length"], 1),
             "order": math.ceil(v["length"] * (1 + more / 100) - 1e-9), "open": v["open"], "glands": v["glands"]}
            for k, v in sorted(t.items())]


# ------------------------------------------------------- wiring diagrams
PER = 14                                                 # signals per sheet
Y0, H = 44, 12.6


def cell(p, x, y, w, h, v, need=True, size=2.2):
    p.rect(x, y, w, h, fill=OPEN if need and opened(v) else "#ffffff", lw=0.15)
    p.text(x + w / 2, y + h / 2, "" if opened(v) else v, size, False, "middle", room=w - 1.2)


def strip(kind, no, rs, motor, cables, part, parts, res, n, total):
    """One junction box or terminal strip: what arrives left, the terminals, what leaves right."""
    doc = res["cfg"]["document"]
    p = Page()
    jb = kind == "JB"
    p.rect(10, 10, 400, 277, lw=0.6)
    p.rect(10, 10, 400, 9, fill="#E8ECF1")
    p.text(210, 14.5, f"{'JUNCTION BOX' if jb else 'MARSHALLING TERMINAL STRIP'}  {no}", 3.8, True, "middle", NAVY)
    left = [("Field device" if jb else "From", 30), ("Term.", 12), ("Cable", 30), ("Pair", 10), ("Core", 12)]
    right = [("Core", 12), ("Pair", 10), ("Cable", 28), ("To", 26)] if jb else \
        [("Isolator / fuse", 32), ("In", 11), ("Out", 11), ("Cable", 24), ("Cabinet", 26), ("Rack, slot, channel", 34), ("Term.", 12)]
    a = 210 - (sum(w for _, w in left + right) + 34 + 16 + (34 if jb else 22)) / 2
    XL = []
    for name, w in left:
        XL.append((a, w))
        p.text(a + w / 2, Y0 - 6, name, 2.3, True, "middle", room=w)
        a += w
    wl, tx = a, a + 34                                   # terminals
    p.text(tx + 8, Y0 - 6, "Terminal", 2.3, True, "middle")
    a = tx + 16 + (34 if jb else 22)
    XR, wr = [], a
    for name, w in right:
        XR.append((a, w))
        p.text(a + w / 2, Y0 - 6, name, 2.3, True, "middle", room=w)
        a += w
    end = Y0 + H * len(rs)
    p.rect(tx - 5, Y0 - 3, 26, H * len(rs) + 3, lw=0.4)
    for i, r in enumerate(rs):
        y = Y0 + i * H
        m = motor[r["io_tag"]]
        col = BLUE if r["is_circuit"] == "IS" else "#000000"
        t = (r["jb_term_1"], r["jb_term_2"], r["jb_screen"]) if jb else (r["ts_term_1"], r["ts_term_2"], r["ts_screen"])
        for k, v in enumerate(t):
            cell(p, tx, y + 3.6 * k, 16, 3.6, v)
        if jb or m:
            L = [("MCC " if m else "") + r["instrument_tag"], (r["field_term_1"], r["field_term_2"]), r["field_cable"], "-",
                 (r["core_1"], r["core_2"])]
        else:
            L = [r["jb_no"], (r["jb_term_1"], r["jb_term_2"]), r["multicable"], r["pair"], (r["pair_core_1"], r["pair_core_2"])]
        if jb:
            R = [(r["pair_core_1"], r["pair_core_2"]), r["pair"], r["multicable"], r["ts_no"]]
        else:
            ex = r["is_circuit"] != "non-IS"
            R = [r["isolator"] if ex else r["fuse"] or "-", (r["iso_in_1"], r["iso_in_2"]) if ex else "-",
                 (r["iso_out_1"], r["iso_out_2"]) if ex else "-", r["system_cable"],
                 r["cabinet"], f"{r['rack']}, {r['slot']}, {r['channel']}" if r["channel"] != "" else "",
                 (r["card_term_1"], r["card_term_2"])]
        for (x, w), v in list(zip(XL, L)) + list(zip(XR, R)):
            if isinstance(v, tuple):
                cell(p, x, y, w, 3.6, v[0])
                cell(p, x, y + 3.6, w, 3.6, v[1])
            else:
                cell(p, x, y, w, 7.2, v)
        for k in (0, 1):
            c = y + 1.8 + 3.6 * k
            p.line(wl, c, tx, c, dash=DASH, color=col, lw=0.3)
            p.line(tx + 16, c, wr, c, dash=DASH, color=col, lw=0.3)
        p.text((wl + tx) / 2 - 1, y + 3.6, r["io_tag"], 2.3, True, "middle", room=26)
        p.line(tx - 14, y + 9, tx, y + 9, dash=(0.5, 0.9), color=GREY)
        if jb:
            p.line(tx + 16, y + 9, tx + 30, y + 9, dash=(0.5, 0.9), color=GREY)
            p.text(tx - 15, y + 9, "screen", 1.9, False, "end", GREY)
        elif i == len(rs) - 1:
            p.line(tx + 18.5, Y0 + 9, tx + 18.5, end + 3, lw=0.4)
            for q, w in enumerate((2.4, 1.6, 0.8)):
                p.line(tx + 18.5 - w, end + 3 + 0.8 * q, tx + 18.5 + w, end + 3 + 0.8 * q)
            p.text(tx + 23, end + 4, "instrument earth", 2, color=GREY)
        if not jb:
            p.line(tx + 16, y + 9, tx + 18.5, y + 9)
    y = 236
    p.line(10, y, 410, y, lw=0.5)
    p.line(300, y, 300, 287, lw=0.5)
    p.text(12, y + 4, "CABLES", 2.3, True)
    used = [c for c in cables if no in (c["from"].split("; ") if jb else c["to"].split("; ")) and c["category"] == "Multicable"]
    lines = [f"{c['cable_no']}   {c['type'] or 'type open'}   {c['from']} to {c['to']}   used {c['used']}"
             + (f", spare {c['spare']}: pair " + ", ".join(free(c, res)) if c["spare"] not in ("", 0) else "") for c in used]
    if not lines:
        lines = ["Cables from the motor control centre: see the cable schedule."] if not jb else ["No numbered multicable yet."]
    for i, s in enumerate(lines[:6]):
        p.text(12, y + 9 + 4 * i, s, 2.3, room=284)
    p.text(12, 279, "Orange: open, to be filled in in the loop data. Blue wires: intrinsically safe circuit.", 2.1, color=GREY)
    p.text(12, 283, "PRELIMINARY: for review by the responsible I&C engineer. Terminal order is not pictorial.", 2.1, color="#9C2A2A")
    p.text(302, y + 4, doc["company"], 3, True, color=NAVY, room=106)
    p.text(302, y + 8.5, "  ".join(v for v in (doc["client"], doc["project_no"], doc["project"]) if v), 2.3, room=106)
    p.line(300, y + 12, 410, y + 12)
    p.text(355, y + 17, "WIRING DIAGRAM", 2.8, True, "middle", GREY)
    p.text(355, y + 24, no + (f"   ({part} of {parts})" if parts > 1 else ""), 5, True, "middle", NAVY, room=106)
    p.line(300, y + 30, 410, y + 30)
    rev = doc["revisions"][-1] if doc["revisions"] else {}
    p.text(302, y + 34, "  ".join(str(rev.get(k, "")) for k in ("rev", "date", "description")), 2.2, room=106)
    p.line(300, y + 38, 410, y + 38)
    p.text(302, y + 41, "DRAWING NO.", 1.9, color=GREY)
    p.text(302, y + 46.5, doc["wiring_diagram_number"], 3, True, room=66)
    p.text(372, y + 41, "REV.", 1.9, color=GREY)
    p.text(372, y + 46.5, rev.get("rev", ""), 3, True)
    p.text(386, y + 41, "SHEET", 1.9, color=GREY)
    p.text(386, y + 46.5, f"{n} of {total}", 3, True, room=22)
    return p


def free(c, res):
    """Numbers of the pairs of a multicable that carry no signal."""
    cap = capacity(c["type"])[0] or 0
    used = {str(r["pair"]) for r in res["loops"]["data"] if str(r["multicable"]) == c["cable_no"]}
    out = [str(k) for k in range(1, cap + 1) if str(k) not in used]
    return out if len(out) < 13 else out[:12] + ["..."]


def sheets(res):
    motor = {s["io_tag"]: x["motor"] for x in res["loops"]["loops"] for s in x["signals"]}
    num = lambda v: (0, int(v)) if str(v).isdigit() else (1, str(v))
    todo = []
    for kind, no, first in (("JB", "jb_no", "jb_term_1"), ("TS", "ts_no", "ts_term_1")):
        by = defaultdict(list)
        for r in res["loops"]["data"]:
            if not opened(r[no]):
                by[str(r[no])].append(r)
        for k, rs in sorted(by.items()):
            rs.sort(key=lambda r: num(r[first]))
            parts = -(-len(rs) // PER)
            todo += [(kind, k, rs[i * PER:(i + 1) * PER], motor, res["cables"]["rows"], i + 1, parts) for i in range(parts)]
    return [(strip(*t, res, n, len(todo)), t[1], t[5], t[6]) for n, t in enumerate(todo, 1)]


def save(res, out):
    folder = os.path.join(out, "wiring")
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):
        if f.startswith("wiring_") and f.endswith(".svg"):
            os.remove(os.path.join(folder, f))
    pages = []
    for p, no, part, parts in sheets(res):
        name = re.sub(r"[^A-Za-z0-9-]+", "_", no) + (f"_{part}" if parts > 1 else "")
        with open(os.path.join(folder, f"wiring_{name}.svg"), "w", encoding="utf-8") as fh:
            fh.write(p.svg())
        pages.append((p, no + (f" ({part})" if parts > 1 else "")))
    pdf = os.path.join(out, "wiring_diagrams.pdf")
    if pages:
        write_pdf(pdf, pages, "Wiring diagrams")
    elif os.path.exists(pdf):
        os.remove(pdf)
    with open(os.path.join(out, "cable_schedule.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        w.writerows(res["cables"]["rows"])


HEAD = [("CABLE", [("cable_no", "Cable no.", 15, 0), ("category", "Category", 11, 0), ("type", "Type", 22, 0),
                   ("size", "Conductor size", 11, 1), ("system", "System", 8, 1), ("is_circuit", "IS / non-IS", 8, 1)]),
        ("ROUTE", [("from", "From", 16, 0), ("to", "To", 14, 0), ("route", "Tray / route", 18, 0),
                   ("length_m", "Length (m)", 9, 1)]),
        ("CONTENT", [("signal_types", "Signals", 9, 1), ("signals", "I/O tags", 44, 0), ("capacity", "Capacity", 9, 1),
                     ("used", "Used", 6, 1), ("spare", "Spare", 6, 1)]),
        ("INSTALLATION", [("gland_from", "Gland from", 11, 1), ("gland_to", "Gland to", 11, 1), ("drum", "Drum no.", 9, 1)]),
        ("", [("remarks", "Remarks", 26, 0)])]


def write_xlsx(res, path, drawings):
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter as L
    import epc_workbook as e
    doc, c = res["cfg"]["document"], res["cables"]
    num = doc["cable_schedule_number"]
    wb = Workbook()
    wb.remove(wb.active)
    e.cover_sheet(wb, doc, "CABLE SCHEDULE", num, doc["io_list_number"], drawings)
    owner = dict(dict.fromkeys(COLS, e.PID), **dict.fromkeys(INPUT, e.INPUT))
    if any(r["category"] == "System" for r in c["rows"]):
        owner["type"] = e.DRAFT
    e.list_sheet(wb, "Cable Schedule", "CABLE SCHEDULE", num, doc, HEAD, c["rows"], owner)
    ws = wb.create_sheet("Take-off")
    for i, w in enumerate((40, 18, 12, 18, 22, 20, 26), 1):
        ws.column_dimensions[L(i)].width = w
    e.title_block(ws, doc, "CABLE TAKE-OFF", num, 7)
    t = c["takeoff"]
    keys = ["type", "size", "cables", "length", "order", "open", "glands"]
    more = res["cfg"]["cables"]["length_allowance_percent"]
    tot = ["TOTAL", ""] + [round(sum(x[k] for x in t), 1) for k in keys[2:]]
    end = e.table(ws, 5, ["Type", "Conductor size", "Cables", "Length (m)", f"Order length, + {more} % (m)",
                          "Cables without length", "Glands"], [[x[k] for k in keys] for x in t] + [tot], bold_last=True)
    e.put(ws, end + 2, 1, "Order length is rounded up per row. Cables without a length are not in the metres. "
          "Two glands per field cable and multicable.", e.F(8, color=e.MUTED), e.mid(wrap=False))
    e.page(ws, doc, num)
    e.open_items(wb, doc, num, [f for f in res["findings"] if f["check"] in CHECKS or f["check"] == "C21"], [], res["checks"])
    wb.active = 1
    wb.save(path)
