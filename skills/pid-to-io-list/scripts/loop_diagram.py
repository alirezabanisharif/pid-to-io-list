"""Instrument loop diagrams (A3, ISA-5.4 layout) and the loop data behind them.

What the P&ID, the index and the I/O List know is drawn. Terminals, junction
boxes and cables are not in those documents: they are columns of the loop data,
to be filled in by the engineer and given back with --loops. An open item is an
orange box on the drawing. See LOOP_DIAGRAMS.md for the rules and their basis.
"""
import csv
import math
import os
import re
from collections import defaultdict

from vector import Page, width, write_pdf

FROM_IO = ["io_tag", "instrument_tag", "signal_type", "system", "is_circuit", "cabinet", "rack", "slot", "channel"]
DRAFT = ["loop_title", "element_tag", "wire_1", "wire_2", "field_term_1", "field_term_2"]
INPUT = ["converter", "manufacturer", "model", "supply", "field_cable", "field_cable_type", "core_1", "core_2", "jb_no",
         "jb_term_1", "jb_term_2", "jb_screen", "multicable", "multicable_type", "pair", "pair_core_1", "pair_core_2",
         "ts_no", "ts_term_1", "ts_term_2", "ts_screen", "isolator", "iso_in_1", "iso_in_2", "iso_out_1", "iso_out_2",
         "iso_supply", "fuse", "system_cable", "card_term_1", "card_term_2", "card_model", "action", "remarks"]
COLS = ["loop"] + FROM_IO + DRAFT + INPUT
CHECKS = {
    "C19": ("Loop diagram: minimum content filled in", "ISA-5.4-1991 5.2"),
    "C20": ("Loop data and I/O List hold the same signals and channels", "Project"),
    "C21": ("A terminal and a pair are used once; IS and non-IS apart", "Project; for IS and non-IS see "
            "IEC 60079-14 (text not consulted)")}
OPEN, BLUE, GREY, NAVY = "#F8CBAD", "#1F6FB5", "#666666", "#1F3A5F"
opened = lambda v: str(v if v is not None else "").strip().upper() in ("", "TBD")


# ----------------------------------------------------------------- loops
def loops(S, index, io):
    """Loops with field wiring: id -> title, signals, functions, links to other loops."""
    from cause_effect import WORDS, is_logic, limit_of
    from pid_to_io import SOFTWARE, connect, split_tag
    D, _, out, inn, _ = connect(S)
    R = {r["tag"]: r for r in index}
    soft = lambda i: D[i]["loc"] in SOFTWARE
    motor = lambda i: D[i]["kind"] == "motor"
    var = lambda i: D[i]["func"][:1]
    boss = {i: i for i in D}

    def top(i):
        while boss[i] != i:
            i = boss[i]
        return i
    by = defaultdict(list)
    for i in D:
        if not motor(i) and D[i]["loop"]:
            by[re.sub(r"[A-Z]$", "", D[i]["loop"])].append(i)
    for g in by.values():                                # one number: linked, or the same measured variable
        for a in g:
            for b in g:
                if a != b and (b in out[a] or (var(a) == var(b) and var(a) not in "SXZHU")):
                    boss[top(a)] = top(b)
    group = defaultdict(list)
    for i in D:
        group[top(i)].append(i)
    known = {D[i]["tag"] for i in D}
    sig = defaultdict(list)
    for s in io:
        sig[s["instrument_tag"]].append(s)

    def far(j, nxt):
        """Text for a link that leaves the loop."""
        t = D[j]["tag"]
        if is_logic(D[j]["func"]):
            more = sorted({D[k]["tag"] for k in nxt[j]})
            if more:
                t += " (" + ", ".join(more[:3]) + (", ..." if len(more) > 3 else "") + ")"
        return t

    res = []
    for g in group.values():
        rows = [s for t in sorted({D[i]["tag"] for i in g}) for s in sig[t]]
        if not rows:
            continue
        rows.sort(key=lambda s: s["direction"] != "Input")
        inside = set(g)
        links, refs = [], []                             # links: tag -> tag in the loop; refs: (tag, text, incoming)
        for i in g:
            for j in sorted(out[i], key=lambda j: D[j]["tag"]):
                if j in inside:
                    links.append((D[i]["tag"], D[j]["tag"]))
                else:
                    refs.append((D[i]["tag"], far(j, out), False))
            for j in sorted(inn[i], key=lambda j: D[j]["tag"]):
                if j not in inside:
                    refs.append((D[i]["tag"], far(j, inn), True, "SIS" if D[j]["loc"] == "SIS" else "BPCS"))
        main = min(g, key=lambda i: (soft(i), D[i]["kind"] != "instrument", D[i]["tag"]))
        num = re.sub(r"[A-Z]$", "", D[main]["loop"])
        tagged = [i for i in g if not soft(i)]
        name = D[main]["tag"] if motor(main) or len(tagged) == 1 and D[main]["kind"] != "instrument" \
            else f"{var(main)}-{num}"
        r = R.get(D[main]["tag"], {})
        what, _, at = str(r.get("service_description") or "").partition(",")
        fn = [D[i]["func"] for i in g if soft(i)]
        lim = next((limit_of(f) for f in fn if "S" in f[1:] and limit_of(f)), "")
        if motor(main):
            title = f"Motor {D[main]['tag']}"
        elif D[main]["kind"] != "instrument":
            title = what
        elif lim:
            title = f"{what} {WORDS[lim]} trip"
        elif any("C" in f[1:] and "Z" not in f for f in fn):
            title = f"{what} control"
        elif any("I" in f[1:] or "Z" in f for f in fn):
            title = f"{what} indication"
        else:
            title = what
        res.append({"loop": name, "title": f"{title},{at}".strip(", ") if at else title, "motor": motor(main),
                    "signals": rows, "links": links, "refs": refs,
                    "functions": [dict(D[i], letters=split_tag(D[i]["tag"])) for i in
                                  sorted(g, key=lambda i: D[i]["tag"]) if soft(i)],
                    "devices": [R[t] for t in dict.fromkeys(D[i]["tag"] for i in g if not soft(i)) if t in R]})
    for t, ss in sig.items():                            # index rows added by hand
        if t not in known:
            r = R[t]
            res.append({"loop": t, "title": r["service_description"] or t, "signals": ss, "links": [], "refs": [],
                        "motor": str(r["instrument_type"]).lower().startswith("motor ("), "functions": [], "devices": [r]})
    n = defaultdict(int)
    for x in res:
        n[x["loop"]] += 1
        if n[x["loop"]] > 1:
            x["loop"] += f"-{n[x['loop']]}"
    res.sort(key=lambda x: (x["motor"], re.sub(r"\D", "", x["loop"]).zfill(9), x["loop"]))
    return res


# ------------------------------------------------------------- loop data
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
            if any("io_tag" in r and "jb_no" in r for r in raw[:12]):
                break
    at = next((i for i, r in enumerate(raw[:12]) if "io_tag" in r and "jb_no" in r), None)
    if at is None:
        raise SystemExit(f"{path}: not loop data (no row with the field names)")
    head, rows = [str(h).strip() for h in raw[at]], []
    for r in raw[at + 1:]:
        d = dict(dict.fromkeys(COLS, ""), **{h: str(v).strip() for h, v in zip(head, r) if h in COLS})
        if d["io_tag"] and d["io_tag"] != "I/O tag":
            rows.append(d)
    return rows


def build(S, index, io, old_path=None):
    F = []
    say = lambda c, sev, item, text: F.append((c, sev, item, text))
    from pid_to_io import split_tag
    L = loops(S, index, io)
    elements = {t for _, t, x in S.notes if "flow element" in x}
    old = {r["io_tag"]: r for r in read(old_path)} if old_path else {}
    where = lambda r: " ".join(str(r[k]) for k in ("cabinet", "rack", "slot", "channel")).strip()
    data = []
    for x in L:
        for s in x["signals"]:
            r = dict.fromkeys(COLS, "")
            r.update({k: s[k] for k in FROM_IO}, loop=x["loop"], loop_title=x["title"],
                     wire_1=s["io_tag"] + "-1", wire_2=s["io_tag"] + "-2")
            if s["signal_type"] in ("AI", "AO", "RTD", "TC", "PULSE"):
                r.update(field_term_1="+", field_term_2="-")
            if s["signal_type"] == "RTD":
                say("C20", "Info", s["io_tag"], f"RTD, {s['signal_spec']}: two wires are drawn, the others are written on the sheet")
            if s["io_tag"] in elements:                  # drawn on the P&ID without a tag of its own
                f, n = split_tag(s["io_tag"])
                r["element_tag"] = s["io_tag"][:s["io_tag"].index(f)] + f"{f[0]}E-{n}"
            if str(s["power_supply"]).startswith("4-wire") and not (old.get(s["io_tag"]) or {}).get("supply"):
                say("C19", "Warning", s["io_tag"], "4-wire device: its own supply is still open")
            o = old.pop(s["io_tag"], None)
            if o:
                r.update({k: o[k] for k in DRAFT + INPUT if o[k]})
                if where(o) and where(o) != where(r):
                    say("C20", "Warning", s["io_tag"], f"channel changed from {where(o)} to {where(r) or 'none'}: "
                        "check the terminals")
            elif old_path:
                say("C20", "Info", s["io_tag"], "new signal: wiring to be filled in")
            s["_wire"] = r
            data.append(r)
        t = next((r["loop_title"] for r in (s["_wire"] for s in x["signals"]) if r["loop_title"] != x["title"]), None)
        x["title"] = t or x["title"]
        for s in x["signals"]:
            s["_wire"]["loop_title"] = x["title"]
    for t, o in old.items():
        used = [f"{w} {o[k]}" for k, w in (("jb_no", "junction box"), ("ts_no", "terminal strip"),
                                           ("multicable", "cable")) if o[k]]
        say("C20", "Warning", t, "no longer in the I/O List"
            + (": free or remove its wiring (" + ", ".join(used) + ")" if used else ""))

    seen = defaultdict(set)
    for r in data:
        for box, terms in (("jb_no", ("jb_term_1", "jb_term_2")), ("ts_no", ("ts_term_1", "ts_term_2")),
                           ("multicable", ("pair",))):
            if r[box]:
                for k in terms:
                    if r[k]:
                        seen[(box, r[box], r[k])].add((r["io_tag"], k))
    words = {"jb_no": ("junction box", "terminal"), "ts_no": ("terminal strip", "terminal"), "multicable": ("cable", "pair")}
    for (box, no, term), users in sorted(seen.items()):
        if len(users) > 1:
            say("C21", "Error", no, f"{words[box][0]} {no}, {words[box][1]} {term} used more than once: "
                + ", ".join(sorted({u for u, _ in users})))
    for box in ("jb_no", "multicable"):
        kinds = defaultdict(lambda: defaultdict(set))
        for r in data:
            if r[box]:
                kinds[r[box]]["ex"].add(r["is_circuit"])
                kinds[r[box]]["sys"].add(r["system"])
        for no, k in sorted(kinds.items()):
            if {"IS", "non-IS"} <= k["ex"]:
                say("C21", "Error" if box == "multicable" else "Warning", no,
                    f"IS and non-IS signals in one {words[box][0]}")
            if len(k["sys"]) > 1:
                say("C21", "Warning", no, f"{' and '.join(sorted(k['sys']))} signals in one {words[box][0]}")
    for x in L:
        rs = [s["_wire"] for s in x["signals"]]
        need = [("terminals at the device", ("field_term_1", "field_term_2")),
                ("field cable", ("field_cable",)),
                ("marshalling terminals", ("ts_no", "ts_term_1", "ts_term_2")), ("screen", ("ts_screen",)),
                ("energy supply", ("supply",)), ("terminals at the I/O card", ("card_term_1", "card_term_2")),
                ("core colours", ("core_1", "core_2") if x["motor"] else ("core_1", "core_2", "pair_core_1", "pair_core_2")), ("I/O channel (run with --assign)", ("channel",))]
        if not x["motor"]:
            need[2:2] = [("junction box", ("jb_no", "jb_term_1", "jb_term_2")), ("multicable and pair", ("multicable", "pair"))]
        miss = [w for w, ks in need if any(opened(r[k]) for r in rs for k in ks)]
        if any(r["is_circuit"] == "IS" and opened(r["isolator"]) for r in rs):
            miss.append("isolator or barrier")
        elif any(r["is_circuit"] == "IS" and any(opened(r[k]) for k in ("iso_in_1", "iso_in_2", "iso_out_1", "iso_out_2",
                                                                       "iso_supply")) for r in rs):
            miss.append("isolator terminals or supply")
        if any(r["is_circuit"] == "TBD" for r in rs):
            miss.append("protection concept (index)")
        if any(f["letters"][0][1:].find("C") >= 0 for f in x["functions"]) and all(opened(r["action"]) for r in rs):
            miss.append("controller action (DIR or REV)")
        if miss:
            say("C19", "Warning", x["loop"], "open: " + ", ".join(miss))
    return {"loops": L, "data": data}, F


# ---------------------------------------------------------------- drawing
X = [10, 118, 160, 262, 322, 410]                        # section limits
ROWS, FOOT = 6, 224
DASH = (2, 1.2)


def bubble(p, x, y, tag, shape="field", r=7):
    from pid_to_io import split_tag
    f, n = split_tag(tag)
    if shape != "field":
        p.rect(x - r, y - r, 2 * r, 2 * r, fill="#ffffff")
    if shape == "SIS":
        p.line(x, y - r, x + r, y, x, y + r, x - r, y, close=True, fill="#ffffff")
    else:
        p.circle(x, y, r, fill="#ffffff")
    if shape != "field":
        p.line(x - r, y, x + r, y)
    k = 1.0 if shape == "SIS" else 1.55
    p.text(x, y - 0.33 * r, f or tag, 0.4 * r, True, "middle", room=k * r)
    p.text(x, y + 0.36 * r, n, 0.36 * r, False, "middle", room=k * r)


def term(p, x, y, vals, w=8, side=5):
    """Terminal block: one box per wire, centred on y."""
    for k, v in enumerate(vals):
        yy = y - 5 + k * side
        p.rect(x, yy, w, side, fill=OPEN if opened(v) else "#ffffff")
        p.text(x + w / 2, yy + side / 2, "" if opened(v) else v, 2.3, False, "middle", room=w - 1)


def tagline(p, x, y, label, v, room, anchor="middle", size=2.4):
    """'Cable W-101', or an orange blank after the label."""
    if opened(v):
        b = min(11, room - width(label, size) - 1)
        w = width(label, size) + 1 + b
        x0 = x - w / 2 if anchor == "middle" else x
        p.text(x0, y, label, size, color=GREY)
        p.rect(x0 + width(label, size) + 1, y - 1.7, b, 3.4, fill=OPEN, lw=0.1, color=GREY)
    else:
        p.text(x, y, str(v) if label in ("JB", "TS", "Cable") else f"{label} {v}", size, False, anchor, room=room)


def arrow(p, x, y, dx, dy, s=1.8):
    n = max(abs(dx), abs(dy))
    dx, dy = dx / n, dy / n
    p.line(x, y, x - s * dx - s * 0.4 * dy, y - s * dy - s * 0.4 * dx, x - s * dx + s * 0.4 * dy,
           y - s * dy + s * 0.4 * dx, close=True, fill="#000000", lw=0.1)


def link(p, *pts):
    """Software link of ISA-5.1: a line with small circles."""
    p.line(*pts)
    q = list(zip(pts[::2], pts[1::2]))
    for (a, b), (c, d) in zip(q, q[1:]):
        n = abs(c - a) + abs(d - b)
        for k in range(1, int(n // 9) + 1):
            t = k * 9 / n
            if n - k * 9 > 3:
                p.circle(a + (c - a) * t, b + (d - b) * t, 0.8, fill="#ffffff", lw=0.2)


def oval(p, x, y, screen=True):
    """Cable symbol round the two wires; screen: its drain goes to the third terminal."""
    n = 24
    pts = [v for k in range(n) for v in (x + 1.3 * math.cos(2 * math.pi * k / n), y + 4.6 * math.sin(2 * math.pi * k / n))]
    p.line(*pts, close=True, lw=0.2)


def wires(p, x1, x2, y, s):
    c = BLUE if s["is_circuit"] == "IS" else "#000000"
    for d in (-2.5, 2.5):
        p.line(x1, y + d, x2, y + d, dash=DASH, color=c, lw=0.3)


def cores(p, x, y, a, b, anchor="start"):
    for d, v in ((-4.1, a), (4.3, b)):
        if not opened(v):
            p.text(x, y + d, v, 2, False, anchor, room=9)


def earth(p, x, y):
    p.line(x, y, x, y + 2)
    for k, w in enumerate((2.2, 1.5, 0.8)):
        p.line(x - w, y + 2 + 0.7 * k, x + w, y + 2 + 0.7 * k)


def field_end(p, y, s, dev, x):
    """Process side, device and its terminals."""
    from pid_to_io import split_tag
    r = s["_wire"]
    if x["motor"]:
        p.text(20, y, s["io_tag"][len(s["instrument_tag"]) + 1:] or s["io_tag"], 2.6, True)
        return
    out = s["direction"] == "Output"
    suffix = s["io_tag"][len(s["instrument_tag"]) + 1:] if s["io_tag"] != s["instrument_tag"] else ""
    valve = out or suffix
    on = str(dev.get("line_or_equipment") or "")
    v = 30
    if '"' in on or not on:                              # a line, else a vessel wall
        p.line(v, y - 11, v, y + 11, lw=0.7)
    else:
        p.line(v - 7, y - 9, v, y - 9, v, y + 9, v - 7, y + 9, lw=0.7)
    p.text(12, y - 13, on, 2.2, color=GREY, room=40)
    if valve:
        p.line(v - 2.2, y - 3.5, v + 2.2, y - 3.5, v - 2.2, y + 3.5, v + 2.2, y + 3.5, close=True, fill="#ffffff")
        p.text(v + 2.2, y + 6.4, str(dev.get("fail_position") or ""), 2.5, True)
        bubble(p, 17.5, y - 3, s["instrument_tag"], r=5.5)
        p.line(23, y - 2.2, v - 1.5, y)
    if out:                                              # actuator, air line, positioner or solenoid
        p.line(v, y, v + 3.5, y)
        n = 10
        p.line(*[c for k in range(n + 1) for c in (v + 3.5 + 3 * math.sin(math.pi * k / n),
                                                  y - 3.2 * math.cos(math.pi * k / n))], close=True, fill="#ffffff")
        p.line(v + 6.5, y, 42, y)
        for d in (0, 1):
            p.line(38 + d, y + 1.2, 39 + d, y - 1.2, lw=0.2)
        p.rect(42, y - 5, 12, 10, fill="#ffffff")
        p.text(48, y - 1.6 if not opened(r["converter"]) else y, "POS" if s["signal_type"] == "AO" else "SOL", 2.3, True, "middle")
        if not opened(r["converter"]):
            p.text(48, y + 1.8, r["converter"], 2, False, "middle", room=11)
        p.rect(46, y + 5, 4, 3.6, fill="#ffffff")
        p.text(48, y + 6.8, "S", 2.1, False, "middle")
        p.line(48, y + 8.6, 48, y + 11.5, 52, y + 11.5)
        tagline(p, 53, y + 11.5, "Air", r["supply"], 40, "start", 2.2)
    else:
        f, n = split_tag(s["instrument_tag"])
        fe = not valve and not opened(r["element_tag"])
        if fe:
            for d in (-1, 1):
                p.line(v + d * 0.9, y - 1.1, v + d * 3.2, y - 1.1, lw=0.5)
                p.line(v + d * 0.9, y + 1.1, v + d * 3.2, y + 1.1, lw=0.5)
            bubble(p, 17.5, y, r["element_tag"], r=5.5)
            p.line(23, y, v - 3.2, y)
        p.line(v + (2.2 if valve else 3.2 if fe else 0), y, 40, y, dash=(1, 1) if valve else None)
        bubble(p, 47, y, f"{suffix}-{n}" if suffix and n else s["instrument_tag"])
        tagline(p, 42, y + 11.5, "Supply", r["supply"], 45, "start", 2.2)


def sheet(x, rows, part, parts, res, no, total):
    doc = res["cfg"]["document"]
    p = Page()
    p.rect(X[0], 10, X[5] - X[0], 277, lw=0.6)
    p.rect(X[0], 10, X[5] - X[0], 13, fill="#E8ECF1")
    p.line(X[0], 16.5, X[5], 16.5)
    for a, b, t in ((0, 2, "ELECTRICAL ROOM" if x["motor"] else "FIELD"), (2, 5, "CONTROL ROOM")):
        p.text((X[a] + X[b]) / 2, 13.3, t, 3, True, "middle", NAVY)
    names = ["MOTOR CONTROL CENTRE" if x["motor"] else "PROCESS AREA", "JUNCTION BOX", "MARSHALLING CABINET",
             "SYSTEM CABINET", "CONTROL FUNCTIONS"]
    for i, t in enumerate(names):
        p.text((X[i] + X[i + 1]) / 2, 19.9, "" if x["motor"] and i == 1 else t, 2.6, True, "middle", NAVY)
        if i:
            p.line(X[i], 10 if i == 2 else 16.5, X[i], FOOT, lw=0.4 if i == 2 else 0.25)
    dev = {d["tag"]: d for d in x["devices"]}
    step = min(46, 168 / max(len(rows) - 1, 1))
    top = 122 - step * (len(rows) - 1) / 2               # centred between header and table
    Y = {s["io_tag"]: top + i * step for i, s in enumerate(rows)}
    if x["motor"]:
        a, b = min(Y.values()) - 12, max(Y.values()) + 9
        p.rect(15, a, 39, b - a, lw=0.4)
        p.text(34.5, a + 3.5, rows[0]["instrument_tag"], 3, True, "middle", room=34)
        p.text(12, b + 4, "Motor starter: see its own circuit diagram.", 2.2, color=GREY)
    for s in rows:
        r, y = s["_wire"], Y[s["io_tag"]]
        jb = not x["motor"]
        field_end(p, y, s, dev.get(s["instrument_tag"], {}), x)
        term(p, 54, y, (r["field_term_1"], r["field_term_2"]), 6)
        # field cable
        end = 130 if jb else 180
        wires(p, 60, end, y, s)
        oval(p, 71, y)
        oval(p, end - 6, y)
        p.line(end - 6, y + 4.6, end - 6, y + 7.5, end, y + 7.5, dash=(0.5, 0.9), color=GREY)
        cores(p, 61, y, r["core_1"], r["core_2"])
        for d, k in ((-3.8, "wire_1"), (4.1, "wire_2")):
            p.text(96, y + d, r[k], 2, False, "middle", GREY, room=36)
        tagline(p, 96, y - 11, "Cable", r["field_cable"], 40)
        if s["signal_type"] == "RTD" and (m := re.search(r"[34](?=-wire)", str(s["signal_spec"]))):
            p.text(96, y + 8, f"{m.group(0)} cores: compensation not drawn", 2, False, "middle", GREY, room=40)
        if not opened(r["field_cable_type"]):
            p.text(96, y - 7.6, r["field_cable_type"], 2, False, "middle", GREY, room=40)
        if jb:
            tagline(p, 134, y - 8, "JB", r["jb_no"], 28)
            term(p, 130, y, (r["jb_term_1"], r["jb_term_2"], r["jb_screen"]))
            wires(p, 138, 180, y, s)
            oval(p, 149, y)
            oval(p, 174, y)
            for a, b, c in ((149, 138, 1), (174, 180, 1)):
                p.line(a, y + 4.6, a, y + 7.5, b, y + 7.5, dash=(0.5, 0.9), color=GREY)
            cores(p, 139, y, r["pair_core_1"], r["pair_core_2"])
            tagline(p, 150.3, y - 11, "Cable", r["multicable"], 18.5)
            if not opened(r["multicable_type"]):
                p.text(150.3, y - 7.6, r["multicable_type"], 2, False, "middle", GREY, room=18.5)
            tagline(p, 152, y, "Pr", r["pair"], 7.6, "start", 2)
        # marshalling
        tagline(p, 184, y - 8, "TS", r["ts_no"], 22)
        term(p, 180, y, (r["ts_term_1"], r["ts_term_2"], r["ts_screen"]))
        earth(p, 184, y + 10)
        safe = lambda a, b: [p.line(a, y + d, b, y + d, dash=DASH, lw=0.3) for d in (-2.5, 2.5)]
        if s["is_circuit"] == "non-IS":
            safe(188, 276)
            if not opened(r["fuse"]):
                p.rect(206, y - 3.5, 7, 2, fill="#ffffff")
                p.line(206, y - 2.5, 213, y - 2.5, lw=0.15)
                p.text(209.5, y - 6, r["fuse"], 2.1, False, "middle", room=30)
        else:
            wires(p, 188, 202, y, s)
            known = s["is_circuit"] == "IS"
            p.rect(202, y - 6, 28, 12, fill="#ffffff" if known else OPEN)
            term(p, 202, y, (r["iso_in_1"], r["iso_in_2"]), 6)
            term(p, 224, y, (r["iso_out_1"], r["iso_out_2"]), 6)
            p.line(208, y + 6, 224, y - 6, lw=0.15)
            p.text(209, y - 3.6, "Ex i" if known else "Ex ?", 2, color=GREY)
            p.text(223, y + 3.6, "safe", 2, False, "end", GREY)
            tagline(p, 216, y - 8.6, "Isolator", r["isolator"], 40, size=2.2)
            p.line(216, y + 6, 216, y + 8.6)
            tagline(p, 216, y + 10.6, "Supply", r["iso_supply"], 44, size=2.1)
            if not opened(r["fuse"]):
                p.text(216, y + 13.8, r["fuse"], 2.1, False, "middle", room=44)
            safe(230, 276)
        if not opened(r["system_cable"]):
            oval(p, 239, y)
            p.text(247, y - 5, r["system_cable"], 2.1, False, "middle", room=26)
        # I/O card
        have = not opened(r["channel"])
        p.rect(276, y - 8, 36, 16, fill="#ffffff" if have else OPEN)
        term(p, 276, y, (r["card_term_1"], r["card_term_2"]), 6)
        p.text(294, y - 10.6, r["cabinet"] or "not assigned", 2.4, True, "middle", room=50)
        p.text(297, y - 5, f"{s['signal_type']}   {s['system']}", 2.7, True, "middle", room=28)
        if have:
            p.text(297, y - 1, f"{r['rack']}   slot {r['slot']}", 2.3, False, "middle", room=28)
            p.text(297, y + 2.6, f"channel {r['channel']}", 2.3, False, "middle", room=28)
        if not opened(r["card_model"]):
            p.text(297, y + 6, r["card_model"], 2.1, False, "middle", GREY, room=28)
        p.text(294, y + 10.4, s["signal_spec"], 2, False, "middle", GREY, room=52)
    functions(p, x, rows, Y)
    footer(p, x, rows, part, parts, doc, no, total)
    return p


def functions(p, x, rows, Y):
    """Functions of the DCS, PLC or SIS right of the cards, and the links to other loops."""
    F = {f["tag"]: f for f in x["functions"]}
    C, U = 312, 352                                      # card edge, first column of functions
    ins = {s["instrument_tag"]: s for s in rows if s["direction"] == "Input" and s["io_tag"] == s["instrument_tag"]}
    outs = {s["instrument_tag"]: s for s in rows if s["direction"] == "Output"}
    dev = lambda a, b: a in ins and (a not in F or a == b)     # a device and its function can share one tag
    depth, todo = {}, [(b, 0) for a, b in x["links"] if dev(a, b) and b in F]
    while todo:
        t, d = todo.pop(0)
        if t in depth:
            continue
        depth[t] = d
        todo += [(b, d + 1) for a, b in x["links"] if a == t and b in F and b != t]
    src = {b: a for a, b in reversed(x["links"]) if a in ins or a in F}
    src.update({b: a for a, b in x["links"] if a == b and a in ins})
    pos, busy = {}, set()
    for t in sorted(F, key=lambda t: (depth.get(t, 0), t)):
        d = min(depth.get(t, 0), 1)
        o = next((b for a, b in x["links"] if a == t and b in outs), None)
        if src.get(t) in ins and dev(src[t], t):
            y = Y[ins[src[t]]["io_tag"]]
        elif src.get(t) in pos:
            y = pos[src[t]][1]
        elif o:
            y = Y[outs[o]["io_tag"]]
        else:
            continue                                     # on another part of the loop
        while (d, round(y)) in busy:
            y += 17
        busy.add((d, round(y)))
        pos[t] = (U + 34 * d, y)
    drawn = set()
    for a, b in x["links"]:
        if dev(a, b) and b in pos:
            (u, v), y = pos[b], Y[ins[a]["io_tag"]]
            link(p, C, y, *(() if abs(v - y) < 1 else (330, y, 330, v)), u - 7, v)
            arrow(p, u - 7, v, 1, 0)
        elif a in pos and b in pos and a != b:
            (u, v), (m, n) = pos[a], pos[b]
            if m > u:
                link(p, u + 7, v, m - 12, v, m - 12, n, m - 7, n)
                arrow(p, m - 7, n, 1, 0)
            else:
                link(p, u, v + 7, m, n - 7)
                arrow(p, m, n - 7, 0, 1)
        elif a in pos and b in outs:
            for s in [s for s in rows if s["instrument_tag"] == b and s["direction"] == "Output"]:
                (u, v), y = pos[a], Y[s["io_tag"]]
                if abs(y - v) < 1:
                    link(p, u - 7, v, C, y)
                else:
                    link(p, u, v + 7 if y > v else v - 7, u, y, C, y)
                arrow(p, C, y, -1, 0)
                drawn.add(s["io_tag"])
    for t, (u, v) in pos.items():
        bubble(p, u, v, t, "SIS" if F[t]["loc"] == "SIS" else "DCS")
        act = next((s["_wire"]["action"] for s in rows if not opened(s["_wire"]["action"])), "")
        if "C" in F[t]["letters"][0][1:]:
            if act:
                p.text(u + 8.5, v + 5.5, act, 2.4, True)
            else:
                p.rect(u + 8.5, v + 4, 8, 3.4, fill=OPEN, lw=0.1, color=GREY)
        if F[t]["alarms"]:
            p.text(u + 8.5, v - 5.5, F[t]["alarms"], 2.4, True)
        k = 0
        for ref in [q for q in x["refs"] if q[0] == t]:
            p.text(u, v - 13.5 - 3 * k, f"{'from' if ref[2] else 'to'} {ref[1]}", 2.3, False, "middle",
                   room=50 if u < 370 else 40)
            if not k:
                p.line(u, v - 7, u, v - 11.5)
                arrow(p, u, v - 7, 0, 1) if ref[2] else arrow(p, u, v - 11.5, 0, -1)
            k += 1
    for s in rows:                                       # signals whose function belongs to another loop
        t, y = s["instrument_tag"], Y[s["io_tag"]]
        if s["io_tag"] in drawn or (s in ins.values() and any(a == t and b in pos for a, b in x["links"])):
            continue
        way = s["direction"] == "Output"
        rs = [q for q in x["refs"] if q[0] == t and q[2] == way and (not way or q[3] == s["system"])]
        if not rs:
            continue
        link(p, C, y, 334, y)
        arrow(p, C, y, -1, 0) if way else arrow(p, 334, y, 1, 0)
        for k, q in enumerate(rs):
            p.text(336, y + 3.2 * k, f"{'from' if way else 'to'} {q[1]}", 2.5, room=72)


def drawing_no(doc, x):
    return doc["loop_diagram_number"].replace("{loop}", x["loop"])


def footer(p, x, rows, part, parts, doc, no, total):
    y = FOOT
    p.line(X[0], y, X[5], y, lw=0.5)
    tx = 300                                             # title block
    p.line(tx, y, tx, 287, lw=0.5)
    cols = [("Tag", 19), ("Description", 40), ("Manufacturer", 24), ("Model", 24), ("Input range", 28), ("Output", 25),
            ("Alarm / trip", 26), ("Fail", 8), ("Ex / area", 30), ("Data sheet", 21), ("Hook-up", 18), ("Location plan", 19),
            ("P&ID", 26)]
    k = (tx - X[0]) / sum(w for _, w in cols)
    u, h = X[0], 4.6
    p.rect(X[0], y, tx - X[0], h, fill="#E8ECF1", lw=0.2)
    wire = {}
    for s in rows:
        wire.setdefault(s["instrument_tag"], s["_wire"])
    tags = list(wire) + [d["tag"] for d in x["devices"]]
    table = []
    for t in dict.fromkeys(tags):
        d = next((d for d in x["devices"] if d["tag"] == t), None)
        if d is None:
            continue
        w = wire.get(t, {})
        field = not x["motor"] and t in wire
        valve = "valve" in str(d["instrument_type"]).lower()
        need = lambda v: str(v or "") or (None if field else "")
        if not opened(w.get("element_tag")):
            table.append((w["element_tag"], "Flow element", "", "", "", "", "", "", "", "", "", "", d["pid_drawing"]))
        rng = f"{d['range_min']} to {d['range_max']} {d['range_units']}" if str(d["range_max"]).strip() else ""
        sig = next((s["signal_spec"] for s in rows if s["instrument_tag"] == t and s["io_tag"] == t), "")
        al = "  ".join(f"{a[6:]} {d[a]}" for a in ("alarm_LL", "alarm_L", "alarm_H", "alarm_HH") if d[a])
        table.append((t, d["instrument_type"], need(w.get("manufacturer")), need(w.get("model")),
                      sig if valve else need(rng), "" if valve else sig, al, d["fail_position"],
                      need(" ".join(str(v) for v in (d["protection_concept"], d["hazardous_area"]) if v)),
                      need(d["datasheet_no"]), need(d["installation_detail_no"]), need(d["location_plan_no"]),
                      d["pid_drawing"]))
    table = table[:7]
    for i, (name, w) in enumerate(cols):
        w *= k
        p.text(u + 1, y + h / 2, name, 2.1, True, room=w - 2)
        for j, row in enumerate(table, 1):
            p.rect(u, y + h * j, w, h, lw=0.1, color="#999999", fill=OPEN if row[i] is None else None)
            p.text(u + 1, y + h * (j + 0.5), row[i] or "", 2.1, room=w - 2)
        u += w
    b = y + h * 8 + 2                                    # notes and reference drawings
    p.line(X[0], b, tx, b, lw=0.2)
    p.line(190, b, 190, 287, lw=0.2)
    p.text(X[0] + 2, b + 3, "NOTES", 2.2, True)
    notes = ["Orange: open, to be filled in in the loop data or the index.",
             "Blue wires: intrinsically safe circuit. Line with circles: software link.",
             "Cable screen earthed in the marshalling cabinet, cut back and insulated at the device.",
             "Terminals are not pictorial."] + \
            [f"{s['io_tag']}: {s['_wire']['remarks']}" for s in rows if s["_wire"]["remarks"]][:2]
    for i, t in enumerate(notes):
        p.text(X[0] + 2, b + 6.2 + 2.7 * i, f"{i + 1}. {t}", 2, room=174)
    p.text(192, b + 3, "REFERENCE DRAWINGS", 2.2, True)
    refs = [("P&ID", "; ".join(dict.fromkeys(d["pid_drawing"] for d in x["devices"] if d["pid_drawing"]))),
            ("Instrument index", doc["index_number"]), ("I/O list", doc["io_list_number"]),
            ("I/O assignment", doc["assignment_number"]), ("Cause and effect", doc["cause_effect_number"])]
    for i, (a, v) in enumerate([q for q in refs if q[1]]):
        p.text(192, b + 6.2 + 2.7 * i, a, 2, color=GREY)
        p.text(217, b + 6.2 + 2.7 * i, v, 2, room=80)
    m, w = tx + 2, X[5] - tx
    p.text(m, y + 3.5, doc["company"], 3, True, color=NAVY, room=w - 4)
    p.text(m, y + 7.8, "  ".join(v for v in (doc["client"], doc["project_no"], doc["project"]) if v), 2.3, room=w - 4)
    p.line(tx, y + 10.5, X[5], y + 10.5)
    p.text(tx + w / 2, y + 14, "INSTRUMENT LOOP DIAGRAM", 2.6, True, "middle", GREY)
    p.text(tx + w / 2, y + 19.6, x["loop"], 5, True, "middle", NAVY, room=w - 4)
    p.text(tx + w / 2, y + 25, x["title"], 2.8, False, "middle", room=w - 4)
    p.line(tx, y + 28, X[5], y + 28)
    c = [("REV", "rev", 0, 9), ("DATE", "date", 9, 19), ("DESCRIPTION", "description", 28, 40), ("BY", "prepared", 68, 13),
         ("CHK", "checked", 81, 13), ("APP", "approved", 94, 16)]
    for name, key, dx, room in c:
        if dx:
            p.line(tx + dx, y + 28, tx + dx, y + 48, lw=0.1)
        p.text(tx + dx + 1, y + 46, name, 1.9, True, color=GREY)
        for i, r in enumerate(doc["revisions"][-4:][::-1]):
            p.text(tx + dx + 1, y + 42 - 4 * i, r.get(key, ""), 2.1, room=room - 2)
    for i in range(4):
        p.line(tx, y + 44 - 4 * i, X[5], y + 44 - 4 * i, lw=0.1)
    p.line(tx, y + 48, X[5], y + 48)
    own = "{loop}" in doc["loop_diagram_number"]
    p.text(m, y + 50.8, "DRAWING NO.", 1.9, color=GREY)
    p.text(m, y + 56.5, drawing_no(doc, x), 3, True, room=68)
    p.line(tx + 74, y + 48, tx + 74, 287)
    p.text(tx + 76, y + 50.8, "REV.", 1.9, color=GREY)
    p.text(tx + 76, y + 56.5, doc["revisions"][-1].get("rev", "") if doc["revisions"] else "", 3, True)
    p.line(tx + 88, y + 48, tx + 88, 287)
    p.text(tx + 90, y + 50.8, "SHEET", 1.9, color=GREY)
    p.text(tx + 90, y + 56.5, f"{part} of {parts}" if own else f"{no} of {total}", 3, True, room=18)
    p.text(tx + 2, y + 61.2, "PRELIMINARY: for review by the responsible I&C engineer.", 2, color="#9C2A2A", room=70)
    if parts > 1 and not own:
        p.text(tx + w - 2, y + 14, f"part {part} of {parts}", 2.3, False, "end")


HEAD = [("SIGNAL", [("loop", "Loop", 11, 0), ("loop_title", "Loop title", 34, 0), ("io_tag", "I/O tag", 16, 0),
                    ("instrument_tag", "Instrument", 12, 0), ("signal_type", "Type", 6, 1), ("system", "System", 8, 1),
                    ("is_circuit", "IS / non-IS", 8, 1)]),
        ("DEVICE", [("element_tag", "Flow element", 10, 0), ("converter", "Positioner / solenoid", 12, 0),
                    ("manufacturer", "Manufacturer", 14, 0), ("model", "Model", 14, 0),
                    ("field_term_1", "Term. 1", 7, 1), ("field_term_2", "Term. 2", 7, 1),
                    ("supply", "Power or air supply", 18, 0)]),
        ("FIELD CABLE", [("field_cable", "Cable no.", 13, 0), ("field_cable_type", "Type", 18, 0), ("wire_1", "Wire 1", 14, 0),
                         ("wire_2", "Wire 2", 14, 0), ("core_1", "Core 1", 7, 1), ("core_2", "Core 2", 7, 1)]),
        ("JUNCTION BOX", [("jb_no", "JB no.", 11, 0), ("jb_term_1", "Term. 1", 7, 1), ("jb_term_2", "Term. 2", 7, 1),
                          ("jb_screen", "Screen", 7, 1)]),
        ("MULTICABLE", [("multicable", "Cable no.", 12, 0), ("multicable_type", "Type", 18, 0), ("pair", "Pair", 6, 1),
                        ("pair_core_1", "Core 1", 7, 1), ("pair_core_2", "Core 2", 7, 1)]),
        ("MARSHALLING", [("ts_no", "Terminal strip", 11, 0), ("ts_term_1", "Term. 1", 7, 1), ("ts_term_2", "Term. 2", 7, 1),
                         ("ts_screen", "Screen", 7, 1), ("isolator", "Isolator / barrier", 14, 0),
                         ("iso_in_1", "Field 1", 7, 1), ("iso_in_2", "Field 2", 7, 1), ("iso_out_1", "Safe 1", 7, 1),
                         ("iso_out_2", "Safe 2", 7, 1), ("iso_supply", "Isolator supply", 16, 0),
                         ("fuse", "Fuse / breaker", 14, 0), ("system_cable", "System cable", 13, 0)]),
        ("I/O CARD", [("cabinet", "Cabinet", 13, 0), ("rack", "Rack", 6, 1), ("slot", "Slot", 5, 1),
                      ("channel", "Channel", 8, 1), ("card_term_1", "Term. 1", 7, 1), ("card_term_2", "Term. 2", 7, 1),
                      ("card_model", "Card model", 14, 0)]),
        ("", [("action", "Action DIR / REV", 8, 1), ("remarks", "Remarks", 24, 0)])]


def save(res, out, drawings):
    d, doc = res["loops"], res["cfg"]["document"]
    folder = os.path.join(out, "loops")
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):                         # sheets of loops that are gone
        if f.startswith("loop_") and f.endswith(".svg"):
            os.remove(os.path.join(folder, f))
    parts = [(x, x["signals"][i:i + ROWS], i // ROWS + 1, -(-len(x["signals"]) // ROWS))
             for x in d["loops"] for i in range(0, len(x["signals"]), ROWS)]
    pages = []
    for n, (x, rows, k, m) in enumerate(parts, 1):
        p = sheet(x, rows, k, m, res, n, len(parts))
        name = re.sub(r"[^A-Za-z0-9-]+", "_", x["loop"]) + (f"_{k}" if m > 1 else "")
        with open(os.path.join(folder, f"loop_{name}.svg"), "w", encoding="utf-8") as fh:
            fh.write(p.svg())
        pages.append((p, x["loop"] + " " + x["title"] + (f" ({k})" if m > 1 else "")))
    if pages:
        write_pdf(os.path.join(out, "loop_diagrams.pdf"), pages, "Instrument loop diagrams")
    with open(os.path.join(out, "loop_data.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, COLS)
        w.writeheader()
        w.writerows(d["data"])


def write_xlsx(res, path, drawings):
    from openpyxl import Workbook
    import epc_workbook as e
    doc = res["cfg"]["document"]
    num = doc["loop_diagram_number"].replace("{loop}", "LOOP")
    wb = Workbook()
    wb.remove(wb.active)
    e.cover_sheet(wb, doc, "LOOP DATA", num, doc["io_list_number"], drawings)
    owner = dict({k: e.PID for k in COLS}, **dict(dict.fromkeys(DRAFT, e.DRAFT), **dict.fromkeys(INPUT, e.INPUT)))
    e.list_sheet(wb, "Loop Data", "LOOP DATA (WIRING)", num, doc, HEAD, res["loops"]["data"], owner)
    e.open_items(wb, doc, num, [f for f in res["findings"] if f["check"] in CHECKS], [], res["checks"])
    wb.active = 1
    wb.save(path)
