#!/usr/bin/env python3
"""P&ID (JSON) -> Instrument Index -> I/O List -> check report.

    python3 pid_to_io.py sheet1_model.json sheet2_model.json --out out/
    python3 pid_to_io.py *_model.json --index out/instrument_index.xlsx --out out/
    python3 pid_to_io.py --index out/instrument_index.xlsx --out out/

Input: <name>_model.json of claude-pid-generator, or graph.json of its P&ID
reader (format "pid-graph/1"). The Instrument Index is the master record; the
I/O List is computed from the index alone and is never edited by hand. Give the
edited index back with --index: what the P&ID says is refreshed, what the
engineer filled in is kept.

SIL is an input from the HAZOP/LOPA team. Nothing in this file computes,
estimates or fills it.
"""
import argparse
import copy
import csv
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict

VERSION = "1.0.0"
HERE = os.path.dirname(os.path.abspath(__file__))

INDEX_COLS = [
    "tag", "loop_number", "measured_variable", "function", "service_description",
    "instrument_type", "pid_drawing", "line_or_equipment", "location", "datasheet_no",
    "installation_detail_no", "location_plan_no", "range_min", "range_max", "range_units",
    "alarm_LL", "alarm_L", "alarm_H", "alarm_HH", "system", "sif_id", "sil_from_lopa",
    "hazardous_area", "protection_concept", "status", "revision",
    # added in data model v1.1: what the I/O List needs and the index did not hold
    "io_signals", "fail_or_normal_state", "redundancy", "alarm_priority", "alarm_class",
    "also_used_by", "sharing_justification", "remarks"]
IO_COLS = [
    "io_tag", "instrument_tag", "loop_number", "signal_type", "signal_spec", "direction",
    "system", "is_circuit", "fail_or_normal_state", "redundancy", "alarm_priority",
    "alarm_class", "cabinet", "rack", "slot", "channel", "cable_no", "remarks"]
SUMMARY_COLS = ["system", "signal_type", "is_circuit", "used", "spare", "total"]

# Refreshed from the P&ID on every run; every other column belongs to the engineer.
PID_OWNED = ["loop_number", "measured_variable", "function", "pid_drawing",
             "line_or_equipment", "location", "status", "revision", "also_used_by"]
# Drafted by the tool, kept once the engineer has changed them.
DRAFTED = ["service_description", "instrument_type", "system", "io_signals",
           "fail_or_normal_state", "redundancy"]
ALARMS = ["alarm_LL", "alarm_L", "alarm_H", "alarm_HH"]
SIGNAL_TYPES = {"AI": "Input", "DI": "Input", "AO": "Output", "DO": "Output"}
SYSTEMS = {"BPCS", "SIS", "F&G", "Package"}
SOFTWARE = {"DCS", "PLC", "SIS", "Computer"}         # shared functions: no field wiring

VARIABLE = {"A": "Analysis", "B": "Burner", "E": "Voltage", "F": "Flow", "G": "Position",
            "H": "Hand", "I": "Current", "J": "Power", "K": "Time", "L": "Level",
            "M": "Moisture", "P": "Pressure", "Q": "Quantity", "R": "Radiation",
            "S": "Speed", "T": "Temperature", "V": "Vibration", "W": "Weight",
            "Z": "Position", "X": "", "U": "", "Y": "", "C": "", "D": "", "N": "", "O": ""}
# Common valve mnemonics that are not built from ISA-5.1 identification letters.
MNEMONIC = {"SDV": "Shutdown valve", "ESDV": "Emergency shutdown valve",
            "BDV": "Blowdown valve", "MOV": "Motor-operated valve", "EIV": "Isolation valve"}


def blank(v):
    return v is None or str(v).strip() == ""


def open_item(v):
    """Blank or still to be determined."""
    return blank(v) or str(v).strip().upper() == "TBD"


# ------------------------------------------------------------------ tag letters
def split_tag(tag):
    """'30-LSHH-0111A' -> ('LSHH', '0111A'); ('', '') if it is no instrument tag;
    letters without a number give an empty loop number (check C1)."""
    m = re.match(r"^(?:\d+-)?([A-Z]{1,5})(?:[-_ ]?(\d+[A-Z0-9-]*))?$", str(tag or "").strip())
    return (m.group(1), m.group(2) or "") if m else ("", "")


def letters(func):
    """Measured variable (with its modifier) and succeeding letters."""
    if not func or func in MNEMONIC or func == "I":
        return "", func or ""
    if len(func) > 2 and func[1] in "DFQJK":
        return func[:2], func[2:]
    if func.startswith(("PSV", "TSV", "PSE")):           # S = safety modifier
        return func[:2], func[2:]
    return func[:1], func[1:]


def role(func, kind, loc):
    """What the device is, for the default signal mapping."""
    if kind in ("control_valve", "onoff_valve", "relief", "regulator", "motor"):
        return kind
    if loc in SOFTWARE:
        return "software"
    _, f = letters(func)
    if "S" in f:
        return "switch"
    if "T" in f:
        return "transmitter"
    if "Y" in f:
        return "relay"
    if f.endswith("E"):
        return "element"
    if "C" in f:
        return "local_controller"
    if any(c in f for c in "IGLWRO"):
        return "indicator"
    return "unknown"


# --------------------------------------------------------------------- readers
class Sheetset:
    """Both input formats reduced to devices and signals."""

    def __init__(self):
        self.dev, self.sig, self.notes = {}, [], []

    def note(self, sev, tag, text):
        if (sev, tag, text) not in self.notes:
            self.notes.append((sev, tag, text))

    def add(self, key, **kw):
        self.dev[key] = dict({"tag": "", "func": "", "loop": "", "kind": "instrument",
                              "loc": "Field", "fail": "", "on": "", "at": "", "alarms": "",
                              "extra": "", "drawing": "", "status": "", "rev": ""}, **kw)


LOC = {("central", "dcs"): "DCS", ("central", "plc"): "PLC", ("central", "sis"): "SIS",
       ("central", "computer"): "Computer", ("central", "discrete"): "Main panel",
       ("local", "discrete"): "Local panel", ("behind", "discrete"): "Main panel (behind)"}


def read_model(m, S, src):
    """claude-pid-generator: <name>_model.json"""
    dwg = m["drawing"]
    N = {n["id"]: n for n in m["nodes"]}
    base = dict(drawing=dwg.get("number") or "", status=dwg.get("status") or "",
                rev=dwg.get("rev") or "")
    eq_name = {t: (e.get("callout") or {}).get("NAME", "") for t, e in m["equipment"].items()}
    key = lambda i: (src, i)

    def where(i):
        """Line tag or equipment tag at node i, and the name to describe it."""
        n = N[i]
        if n["kind"] == "nozzle":
            return n["owner"], eq_name.get(n["owner"], "")
        ps = [p for p in m["pieces"] if i in p["nodes"]]
        for p in ps:
            if p["tags"]:
                return p["tags"][0], ""
        for p in ps:                                    # short untagged piece at a nozzle
            for j in p["nodes"]:
                if N[j]["kind"] == "nozzle":
                    return N[j]["owner"], eq_name.get(N[j]["owner"], "")
        return "", ""

    lead = {}
    for e in m["edges"]:
        if not e.get("signal"):
            for a, b in ((e["a"], e["b"]), (e["b"], e["a"])):
                if N[b]["kind"] == "instrument":
                    lead[b] = a
    kinds = {"cv": "control_valve", "onoff": "onoff_valve", "psv": "relief",
             "regulator": "regulator", "instrument": "instrument"}
    for n in m["nodes"]:
        k = n["kind"]
        if k == "motor":
            o = n.get("owner") or ""
            S.add(key(n["id"]), tag=o, kind="motor", on=o, at=eq_name.get(o, ""), **base)
        elif k in kinds:
            func, loop = n.get("func"), n.get("loop")
            if func is None:
                func, loop = split_tag(n.get("tag"))
            if not n.get("tag"):
                S.note("Warning", "(no tag)", f"{k} without a tag on {base['drawing']}: not in the index")
                continue
            loc = "Field"
            if k == "instrument" and (n.get("loc") != "field" or n.get("ikind") != "discrete"):
                loc = LOC.get(("central", n["ikind"])) if n.get("ikind") in ("dcs", "plc", "sis", "computer") \
                    else LOC.get((n.get("loc"), "discrete"), "Field")
            on, at = where(lead.get(n["id"], n["id"])) if loc not in SOFTWARE or n["id"] in lead else ("", "")
            S.add(key(n["id"]), tag=n["tag"], func=func or "", loop=loop or "", kind=kinds[k], loc=loc,
                  fail=n.get("fail") or "", on=on, at=at, alarms=n.get("extra") or "",
                  extra=f"set {n['set']}, {n['size']}, {n['case']}" if k == "psv" else "", **base)
        elif k == "fe" and n.get("inst"):
            S.note("Info", n["inst"], "flow element on the line has no tag of its own on the P&ID; "
                   "add its index row by hand (data sheet per ISO 5167 or the maker)")
    for s in m["signals"]:
        S.sig.append((key(s["a"]), key(s["b"])))


def read_graph(g, S, src):
    """claude-pid-generator P&ID reader: graph.json (pid-graph/1)"""
    N = {n["id"]: n for n in g["nodes"]}
    sheets = {s["page"]: s for s in g.get("sheets", [])}
    status = {"issued for design": "IFD", "issued for construction": "IFC",
              "issued for review": "IFR"}
    kinds = {"control_valve": "control_valve", "on_off_valve": "onoff_valve",
             "motor_operated_valve": "onoff_valve", "solenoid_valve": "onoff_valve",
             "relief_valve": "relief", "rupture_disc": "relief", "regulator": "regulator"}
    locs = {"field": "Field", "dcs": "DCS", "plc": "PLC", "sis": "SIS", "local": "Local panel",
            "behind": "Main panel (behind)", "panel": "Main panel"}
    label = lambda i: (N[i].get("tag") or N[i].get("name") or "") if i in N else ""
    on = {}
    for e in g["edges"]:
        if e["type"] == "MEASURES":
            on[e["source"]] = e["target"]
        elif e["type"] == "FLOWS_TO":
            for a, b in ((e["source"], e["target"]), (e["target"], e["source"])):
                if N.get(b, {}).get("type") == "PipeSegment" and label(b):
                    on.setdefault(a, b)

    def base(n):
        p = (n.get("provenance") or [{}])[0]
        s = sheets.get(p.get("page"), {})
        st = str(s.get("status") or "")
        return dict(drawing=s.get("number") or p.get("sheet") or "",
                    status=status.get(st.lower(), st), rev=s.get("revision") or "")

    for i, n in N.items():
        at = n.get("attributes") or {}
        if n["type"] == "Instrument" or (n["type"] == "Component" and n.get("kind") in kinds):
            kind = "instrument" if n["type"] == "Instrument" else kinds[n["kind"]]
            if not n.get("tag"):
                S.note("Warning", "(no tag)", f"{n.get('kind')} {i} has no tag: not in the index")
                continue
            func, loop = split_tag(n["tag"])
            t = on.get(i, "")
            al = at.get("alarms") or ""
            S.add((src, i), tag=n["tag"], func=func or at.get("isa_letters") or "",
                  loop=loop or at.get("loop") or "", kind=kind,
                  loc=locs.get(at.get("location"), "Field") if kind == "instrument" else "Field",
                  fail=at.get("fail_position") or "", on=label(t),
                  at=(N.get(t, {}).get("name") or "") if N.get(t, {}).get("type") == "Equipment" else "",
                  alarms="/".join(al) if isinstance(al, list) else al,
                  extra=", ".join(str(at[k]) for k in ("set", "size", "case") if at.get(k)), **base(n))
    for e in g["edges"]:
        if e["type"] == "SIGNAL_TO":
            for i in (e["source"], e["target"]):
                n = N[i]
                if n["type"] == "Equipment" and (src, i) not in S.dev:
                    S.add((src, i), tag=n["tag"], kind="motor", on=n["tag"], at=n.get("name") or "", **base(n))
            S.sig.append(((src, e["source"]), (src, e["target"])))
    for i, n in N.items():
        if n["type"] == "Equipment" and (src, i) not in S.dev and re.search(
                "pump|compressor|blower|fan|agitator", n.get("kind") or ""):
            S.note("Warning", n["tag"], "no signal to this machine and the reader does not record its "
                   "driver: no motor I/O generated, add the row by hand if it is motor driven")


def read_pid(paths):
    S = Sheetset()
    for n, p in enumerate(paths):
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        fmt = d.get("format", "pid-model/1")            # generators before v1.8 wrote no format
        if fmt == "pid-graph/1":
            read_graph(d, S, n)
        elif fmt == "pid-model/1" and "drawing" in d and "pieces" in d:
            read_model(d, S, n)
        else:
            raise SystemExit(f"{p}: format '{d.get('format')}' not supported; "
                             "expected a pid-model/1 or pid-graph/1 file")
    return S


# ----------------------------------------------------------------- P&ID -> index
def build_index(S, cfg):
    """One draft row per device. Bubbles of one shared function (DCS, PLC, SIS)
    repeated on the drawings are one device; a physical device drawn twice under
    one tag stays two rows, so C2 reports it."""
    ident, group = {}, {}
    for k, d in S.dev.items():
        ident[k] = ("fn", d["tag"], d["loc"]) if d["loc"] in SOFTWARE or d["kind"] == "motor" else k
        group.setdefault(ident[k], []).append(d)
    D = {i: g[0] for i, g in group.items()}
    out, inn = defaultdict(set), defaultdict(set)
    for a, b in S.sig:
        if a in ident and b in ident:
            out[ident[a]].add(ident[b])
            inn[ident[b]].add(ident[a])
        else:
            S.note("Warning", "(signal)", "a signal starts or ends on something that is not an instrument")

    soft = lambda i: D[i]["loc"] in SOFTWARE
    final = lambda i: D[i]["kind"] in ("control_valve", "onoff_valve", "motor")

    def shared(i, nxt):
        """First shared functions reached from i through field devices."""
        seen, todo, hit = {i}, list(nxt[i]), set()
        while todo:
            j = todo.pop()
            if j in seen:
                continue
            seen.add(j)
            if soft(j):
                hit.add(j)
            else:
                todo += nxt[j]
        return hit

    def reaches_final(i):
        seen, todo = set(), [i]
        while todo:
            j = todo.pop()
            if j in seen:
                continue
            seen.add(j)
            if final(j):
                return True
            todo += out[j]
        return False

    sys_of = lambda i: "SIS" if D[i]["loc"] == "SIS" else "BPCS"
    controls = lambda i: "C" in letters(D[i]["func"])[1] or reaches_final(i)
    tags = lambda s: ", ".join(sorted(D[j]["tag"] for j in s))
    rows = []
    for i, d in D.items():
        r = dict.fromkeys(INDEX_COLS, "")
        mv, fn = letters(d["func"])
        ro = role(d["func"], d["kind"], d["loc"])
        rem, sigs, system, also = [], "", "", ""
        near = shared(i, inn if final(i) else out)
        sis = {j for j in near if sys_of(j) == "SIS"}
        bpcs = near - sis
        if ro == "software":
            system = sys_of(i)
            if system == "BPCS" and reaches_final(i) and any(D[j]["loc"] == "SIS" for j in inn[i]):
                also = "SIS"
                rem.append(f"in the trip path of {tags(j for j in inn[i] if D[j]['loc'] == 'SIS')}")
        elif ro == "motor":
            system = cfg["motor_system"]
            sigs = cfg["signals"]["motor"] + (f"; {cfg['signals']['motor_trip']}" if sis else "")
            if sis:
                rem.append(f"tripped by {tags(sis)}")
        elif ro in ("relief", "regulator"):
            rem.append(d["extra"] or "self-acting, no signal")
        else:
            system = "SIS" if sis else "BPCS" if bpcs else ""
            sigs = cfg["signals"].get(ro, "")
            if sis and any(controls(j) for j in bpcs):
                also = "BPCS"
                rem.append(f"SIS: {tags(sis)}; BPCS: {tags(j for j in bpcs if controls(j))}")
            elif sis:
                rem.append(f"SIS: {tags(sis)}")
            if ro == "element" and near:
                sigs = cfg["signals"]["transmitter"]
                rem.append("sensor wired direct: confirm RTD/TC input type")
            if ro == "indicator" and near:
                S.note("Warning", d["tag"], "indicator with a signal to a shared function: "
                       "no I/O generated, check the function letters")
            if ro in ("unknown", "local_controller"):
                S.note("Warning", d["tag"], f"no default signal mapping for '{d['func']}': "
                       "fill io_signals in the index")
            if sigs and not near:
                S.note("Warning", d["tag"], "generates I/O but no signal to or from a shared function is "
                       "drawn on the P&ID: system left blank")
        what = VARIABLE.get(mv[:1], "")
        kind_name = {"control_valve": "Control valve", "onoff_valve": MNEMONIC.get(d["func"], "On/off valve"),
                     "relief": "Relief valve", "regulator": "Self-acting regulator",
                     "motor": "Motor (MCC interface)", "software": f"{d['loc']} function",
                     "transmitter": f"{what} transmitter", "switch": f"{what} switch",
                     "indicator": f"{what} {'gauge glass' if fn == 'G' and mv == 'L' else 'indicator'}",
                     "relay": "Relay / converter", "element": f"{what} element"}.get(ro, "")
        if ro == "software" and d["func"] == "I":
            kind_name = f"Interlock ({d['loc']} logic)"
        at = f"{d['at']} ({d['on']})" if d["at"] and d["at"] != d["on"] and d["on"] not in d["at"] \
            else d["at"] or (f"line {d['on']}" if d["on"] and d["kind"] != "motor" else d["on"])
        head = {"control_valve": f"{what} control valve", "motor": "Motor",
                "relief": f"{what} relief"}.get(ro, what or kind_name)
        r.update(tag=d["tag"], loop_number=d["loop"], measured_variable=mv, function=fn,
                 instrument_type=kind_name.strip()[:1].upper() + kind_name.strip()[1:],
                 service_description=f"{head}, {at}".strip(", ") if at else "",
                 pid_drawing="; ".join(sorted({x["drawing"] for x in group[i]})),
                 line_or_equipment=d["on"], location=d["loc"] if ro != "motor" else "Field",
                 system=system, status=d["status"], revision=d["rev"], io_signals=sigs or "none",
                 fail_or_normal_state=d["fail"], also_used_by=also, remarks="; ".join(rem),
                 redundancy="1oo1" if sigs and system == "BPCS" else "")
        if ro == "motor":
            r.update(measured_variable="", function="")
        rows.append((i, r))
    # A limit drawn on the P&ID (LSLL bubble, H/L letters) is a set point that must exist.
    R = dict(rows)
    for i, d in D.items():
        fn = letters(d["func"])[1]
        lim = set(re.findall(r"\b(HH|LL|H|L)\b", d["alarms"]))
        m = re.search(r"[SA](HH|LL|H|L)$", fn)
        if m:
            lim.add(m.group(1))
        if not lim:
            continue
        host, seen, todo = i, set(), [i]
        while todo:                                     # the measurement behind the function
            j = todo.pop()
            if j in seen:
                continue
            seen.add(j)
            if role(D[j]["func"], D[j]["kind"], D[j]["loc"]) in ("transmitter", "switch", "element"):
                host = j
                break
            todo += inn[j]
        for x in lim:
            R[host]["alarm_" + x] = "TBD"
    order = {"motor": 1}
    return [r for _, r in sorted(rows, key=lambda t: (
        order.get(D[t[0]]["kind"], 0), re.sub(r"\D", "", t[1]["loop_number"]) or "~",
        t[1]["loop_number"], t[1]["tag"]))]


def merge(new, old, S):
    """P&ID facts from `new`, engineering data from `old` (the edited index)."""
    pool = defaultdict(list)
    for r in old:
        pool[str(r.get("tag", "")).strip()].append(r)
    out = []
    for n in new:
        r = dict(n)
        if pool.get(n["tag"]):
            o = pool[n["tag"]].pop(0)
            for c in INDEX_COLS:
                v = o.get(c, "")
                if c == "tag" or blank(v):
                    continue
                if c in PID_OWNED:
                    if str(v) != str(n[c]) and c not in ("status", "revision"):
                        S.note("Info", n["tag"], f"{c} follows the P&ID: '{v}' -> '{n[c]}'")
                    continue
                if c in ("system", "io_signals", "fail_or_normal_state") and not blank(n[c]) and str(v) != str(n[c]):
                    S.note("Info", n["tag"], f"{c} kept from the index: '{v}' (P&ID default '{n[c]}')")
                r[c] = v
        elif old:
            S.note("Info", n["tag"], "new on the P&ID: row added to the index")
        out.append(r)
    for tag, rs in pool.items():
        for o in rs:
            out.append({c: o.get(c, "") for c in INDEX_COLS})
            S.note("Warning", tag, "in the index but not on the P&IDs given: row kept, "
                   "delete it if the device was removed")
    return out


# ------------------------------------------------------------- index -> I/O list
def parse_signals(text):
    """'DO; ZSO:DI; TRIP:DO@SIS' -> [('', 'DO', ''), ('ZSO', 'DI', ''), ('TRIP', 'DO', 'SIS')]"""
    out = []
    if blank(text) or str(text).strip().lower() == "none":
        return out
    for part in str(text).split(";"):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(?:([A-Za-z0-9]+)\s*:\s*)?(AI|AO|DI|DO)(?:\s*@\s*(\S+))?$", part)
        if not m:
            raise ValueError(f"cannot read '{part}'; write e.g. 'AI' or 'DO; ZSO:DI; ZSC:DI@SIS'")
        out.append((m.group(1) or "", m.group(2), m.group(3) or ""))
    return out


def is_circuit(protection):
    """IS / non-IS, or TBD while the protection concept is open: an open item is
    never counted as non-IS."""
    if open_item(protection):
        return "TBD"
    return "IS" if re.match(r"^\s*(Ex\s*)?i[abc]?\b", str(protection), re.I) else "non-IS"


def build_io(index, cfg):
    """The I/O List, from the index alone."""
    rows, bad = [], []
    for r in index:
        try:
            sigs = parse_signals(r["io_signals"])
        except ValueError as e:
            bad.append((r["tag"], str(e)))
            continue
        motor = str(r["instrument_type"]).lower().startswith("motor (")
        for suffix, typ, system in sigs:
            out = SIGNAL_TYPES[typ] == "Output"
            rows.append(dict(dict.fromkeys(IO_COLS, ""), **{
                "io_tag": f"{r['tag']}-{suffix}" if suffix else r["tag"],
                "instrument_tag": r["tag"], "loop_number": r["loop_number"], "signal_type": typ,
                "signal_spec": cfg["signal_spec"]["motor " + typ if motor else typ],
                "direction": SIGNAL_TYPES[typ], "system": system or r["system"],
                "is_circuit": "non-IS" if motor and open_item(r["protection_concept"])
                else is_circuit(r["protection_concept"]),
                "fail_or_normal_state": r["fail_or_normal_state"] if out else "",
                "redundancy": r["redundancy"] if not system or system == r["system"] else "",
                "alarm_priority": r["alarm_priority"] if typ in ("AI", "DI") and not suffix else "",
                "alarm_class": r["alarm_class"] if typ in ("AI", "DI") and not suffix else "",
                "remarks": r["remarks"] if system or not suffix else ""}))
    return rows, bad


def build_summary(io, cfg):
    """Counts by system x signal type x IS / non-IS. Spare = used x spare %, rounded up."""
    n = Counter((r["system"] or "TBD", r["signal_type"], r["is_circuit"]) for r in io)
    pct = cfg["spare_percent"]
    rows = []
    for (s, t, c), u in sorted(n.items()):
        sp = math.ceil(u * pct.get(s, pct["default"]) / 100 - 1e-9)
        rows.append({"system": s, "signal_type": t, "is_circuit": c, "used": u, "spare": sp,
                     "total": u + sp})
    return rows


# ---------------------------------------------------------------------- checks
CHECKS = {
    "C1": ("Every instrument has a loop number", "ANSI/ISA-5.1-2009 A.2.2, A.4"),
    "C2": ("Every tag is unique", "ANSI/ISA-5.1-2009 A.3.2"),
    "C3": ("Minimum index fields are filled or marked TBD", "ANSI/ISA-5.1-2009 A.2.2"),
    "C4": ("SIS devices and logic not shared with the BPCS without a recorded justification",
           "IEC 61511-1:2003 11.2.4, 11.2.10 (superseded by edition 2, 2016)"),
    "C5": ("SIL from HAZOP/LOPA recorded for every SIS instrument",
           "IEC 61511-1:2003 9.2.2, 10.3.1"),
    "C6": ("IS and non-IS signals counted separately",
           "IEC 60079-11 6.2.1 (terminals); installation rules are in IEC 60079-14"),
    "C7": ("Spare capacity per system and signal type",
           "API RP 554:1995 2.4.5.9 (PLC), 2.5.2.9.1 (DCS); project specification overrides"),
    "C8": ("Every alarm set point has a priority and class", "ANSI/ISA-18.2-2016 9.2.1")}


def run_checks(index, io, summary, bad, cfg):
    F = []
    add = lambda c, sev, tag, text: F.append({"check": c, "severity": sev, "item": tag, "finding": text})
    is_motor = lambda r: str(r["instrument_type"]).lower().startswith("motor (")
    for r in index:
        tag = r["tag"]
        if blank(r["loop_number"]) and not is_motor(r):
            add("C1", "Error", tag, "no loop number")
        if r["location"] not in SOFTWARE and not is_motor(r):
            miss = [c for c in ("service_description", "pid_drawing", "datasheet_no",
                                "installation_detail_no", "location_plan_no") if blank(r[c])]
            if miss:
                add("C3", "Warning", tag, "blank: " + ", ".join(miss))
        elif blank(r["pid_drawing"]):
            add("C3", "Warning", tag, "blank: pid_drawing")
        if not blank(r["also_used_by"]) and open_item(r["sharing_justification"]):
            add("C4", "Error", tag, f"{r['system']} item also used by the {r['also_used_by']} "
                f"({r['remarks']}): separate it or fill sharing_justification")
        physical = r["location"] not in SOFTWARE
        try:
            sis = physical and (r["system"] == "SIS" or any(
                s == "SIS" for _, _, s in parse_signals(r["io_signals"])))
        except ValueError:
            sis = physical and r["system"] == "SIS"
        if sis and open_item(r["sil_from_lopa"]):
            add("C5", "Error", tag, "sil_from_lopa missing: enter the value from the HAZOP/LOPA report")
        if sis and open_item(r["sif_id"]):
            add("C5", "Warning", tag, "sif_id missing: which safety function does it belong to?")
        lim = [c[6:] for c in ALARMS if not blank(r[c])]
        gaps = []
        for col, word in (("alarm_priority", "priority"), ("alarm_class", "class")):
            v = str(r[col] or "")
            given = dict(p.split(":", 1) for p in re.split(r"[;,]\s*", v) if ":" in p)
            given = {k.strip(): x for k, x in given.items()}
            miss = [x for x in lim if open_item(given.get(x))] if given else lim if open_item(v) else []
            if miss:
                gaps.append(f"no {word} for " + ", ".join(miss))
        tbd = [c[6:] for c in ALARMS if str(r[c]).strip().upper() == "TBD"]
        if tbd:
            gaps.insert(0, "no value for " + ", ".join(tbd))
        if gaps:
            add("C8", "Warning", tag, "alarm/trip limit: " + "; ".join(gaps))
    for what, col, rows in (("index", "tag", index), ("I/O List", "io_tag", io)):
        for t, n in Counter(r[col] for r in rows).items():
            if n > 1 and (what == "index" or Counter(r["tag"] for r in index)[t] < 2):
                add("C2", "Error", t, f"{n} rows with this tag in the {what}")
    for tag, text in bad:
        add("IO", "Error", tag, "io_signals: " + text)
    for r in io:
        if blank(r["system"]):
            add("IO", "Warning", r["io_tag"], "I/O signal without a system: counted under TBD")
        elif r["system"] not in SYSTEMS:
            add("IO", "Warning", r["io_tag"], f"unknown system '{r['system']}'")
    c = Counter(r["is_circuit"] for r in io)
    add("C6", "Info", "all", f"IS {c['IS']}, non-IS {c['non-IS']}, TBD {c['TBD']} "
        "(TBD: protection_concept is blank)")
    by = defaultdict(lambda: [0, 0])
    for s in summary:
        by[(s["system"], s["signal_type"])][0] += s["used"]
        by[(s["system"], s["signal_type"])][1] += s["spare"]
    for (s, t), (u, p) in by.items():
        add("C7", "Info", f"{s} {t}", f"{u} used + {p} spare = {u + p}")
    sev = {"Error": 0, "Warning": 1, "Info": 2}
    return sorted(F, key=lambda f: (sev[f["severity"]], f["check"], f["item"]))


# --------------------------------------------------------------------- files
def read_table(path):
    if path.lower().endswith(".csv"):
        with open(path, newline="", encoding="utf-8-sig") as fh:
            txt = fh.read()
        head = txt.split("\n", 1)[0]
        rd = csv.reader(txt.splitlines(), delimiter=";" if head.count(";") > head.count(",") else ",")
        raw = list(rd)
    else:
        from openpyxl import load_workbook
        ws = load_workbook(path, data_only=True).worksheets[0]
        raw = [["" if v is None else v for v in r] for r in ws.iter_rows(values_only=True)]
    if not raw:
        raise SystemExit(f"{path}: empty")
    head = [str(h).strip() for h in raw[0]]
    if "tag" not in head:
        raise SystemExit(f"{path}: no 'tag' column in the first row")
    rows = []
    for r in raw[1:]:
        if any(not blank(v) for v in r):
            d = dict.fromkeys(INDEX_COLS, "")
            d.update({h: (str(v).strip() if isinstance(v, str) else v) for h, v in zip(head, r) if h in d})
            d["loop_number"], d["tag"] = str(d["loop_number"]), str(d["tag"])
            rows.append(d)
    return rows


def write_csv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:      # BOM: Excel reads UTF-8
        w = csv.DictWriter(fh, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def write_xlsx(path, sheets):
    """sheets: [(name, columns, rows, {column: header colour group})]"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    fills = {"pid": "D9E2EC", "draft": "E8EEDC", "input": "FFF2CC", "": "D9E2EC"}
    line = Border(bottom=Side(style="thin", color="D0D0D0"))
    wb = Workbook()
    wb.remove(wb.active)
    for name, cols, rows, group in sheets:
        ws = wb.create_sheet(name)
        for j, c in enumerate(cols, 1):
            h = ws.cell(1, j, c)
            h.font = Font(name="Arial", size=9, bold=True)
            h.fill = PatternFill("solid", fgColor=fills[group.get(c, "")])
            h.alignment = Alignment(wrap_text=True, vertical="center")
            width = max([len(c) * 1.1] + [min(len(str(r.get(c, ""))), 46) for r in rows])
            ws.column_dimensions[get_column_letter(j)].width = max(8, width + 2)
            for i, r in enumerate(rows, 2):
                v = r.get(c, "")
                cell = ws.cell(i, j)
                if not blank(v):
                    cell.value = v
                    if isinstance(v, str):                       # text stays text: loop 0110, "=..."
                        cell.data_type = "s"
                        cell.number_format = "@"
                cell.font = Font(name="Arial", size=9)
                cell.alignment = Alignment(vertical="top", wrap_text=len(str(v)) > 46)
                cell.border = line
        ws.row_dimensions[1].height = 28
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
        ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", 8            # A3
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_title_rows = "1:1"
    wb.save(path)


def report(index, io, summary, findings, notes, cfg):
    n = Counter(f["severity"] for f in findings)
    esc = lambda s: str(s).replace("|", "\\|")
    L = ["# Check report", "",
         f"pid_to_io.py {VERSION}. {len(index)} index rows, {len(io)} I/O signals: "
         f"**{n['Error']} errors, {n['Warning']} warnings**.", "", "## Checks", "",
         "| Check | What | Errors | Warnings | Basis |", "|---|---|---|---|---|"]
    for c, (what, basis) in CHECKS.items():
        k = Counter(f["severity"] for f in findings if f["check"] == c)
        L.append(f"| {c} | {what} | {k['Error']} | {k['Warning']} | {basis} |")
    L += ["", "## Findings", "", "| Severity | Check | Item | Finding |", "|---|---|---|---|"]
    L += [f"| {f['severity']} | {f['check']} | {esc(f['item'])} | {esc(f['finding'])} |" for f in findings]
    if notes:
        L += ["", "## Notes from reading the P&ID and the index", "",
              "| Severity | Item | Note |", "|---|---|---|"]
        L += [f"| {s} | {esc(t)} | {esc(x)} |" for s, t, x in notes]
    L += ["", "## I/O count", "", "| System | Type | IS / non-IS | Used | Spare | Total |",
          "|---|---|---|---|---|---|"]
    L += [f"| {s['system']} | {s['signal_type']} | {s['is_circuit']} | {s['used']} | {s['spare']} "
          f"| {s['total']} |" for s in summary]
    pct = ", ".join(f"{k} {v} %" for k, v in cfg["spare_percent"].items())
    L += ["", f"Spare = used signals x spare percentage ({pct}), rounded up per row. Spare cabinet space "
          "is not included.", "",
          "Preliminary engineering data. SIL, area classification and set points are inputs, "
          "and the lists need the review of the responsible I&C engineer."]
    return "\n".join(L) + "\n"


def load_config(path=None):
    with open(os.path.join(HERE, "config", "default.json"), encoding="utf-8") as fh:
        cfg = json.load(fh)
    if path:
        with open(path, encoding="utf-8") as fh:
            for k, v in json.load(fh).items():
                if k not in cfg:
                    raise SystemExit(f"{path}: unknown setting '{k}'")
                cfg[k] = dict(cfg[k], **v) if isinstance(v, dict) else v
    return cfg


def convert(pids, index_path=None, cfg=None):
    cfg = cfg or load_config()
    S = read_pid(pids)
    old = read_table(index_path) if index_path else []
    index = merge(build_index(S, cfg), old, S) if pids else copy.deepcopy(old)
    io, bad = build_io(index, cfg)
    summary = build_summary(io, cfg)
    return {"index": index, "io": io, "summary": summary, "notes": S.notes, "cfg": cfg,
            "findings": run_checks(index, io, summary, bad, cfg)}


def save(res, out):
    os.makedirs(out, exist_ok=True)
    p = lambda n: os.path.join(out, n)
    group = {c: "pid" if c in PID_OWNED or c == "tag" else "draft" if c in DRAFTED else "input"
             for c in INDEX_COLS}
    write_csv(p("instrument_index.csv"), INDEX_COLS, res["index"])
    write_csv(p("io_list.csv"), IO_COLS, res["io"])
    write_csv(p("io_summary.csv"), SUMMARY_COLS, res["summary"])
    with open(p("check_report.md"), "w", encoding="utf-8") as fh:
        fh.write(report(**{k: res[k] for k in ("index", "io", "summary", "findings", "notes", "cfg")}))
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        print("openpyxl is not installed: CSV files only (pip install openpyxl for Excel)")
        return
    write_xlsx(p("instrument_index.xlsx"), [("Instrument Index", INDEX_COLS, res["index"], group)])
    write_xlsx(p("io_list.xlsx"), [("IO List", IO_COLS, res["io"], {}),
                                   ("IO Summary", SUMMARY_COLS, res["summary"], {})])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pid", nargs="*", help="model.json (P&ID generator) or graph.json (P&ID reader)")
    ap.add_argument("--index", help="edited Instrument Index (.xlsx or .csv) to carry forward")
    ap.add_argument("--config", help="project settings (.json) on top of config/default.json")
    ap.add_argument("--out", default="out", help="output folder (default: out)")
    ap.add_argument("--strict", action="store_true", help="exit code 1 when a check gives an error")
    a = ap.parse_args(argv)
    if not a.pid and not a.index:
        ap.error("give at least one P&ID JSON or --index")
    res = convert(a.pid, a.index, load_config(a.config))
    save(res, a.out)
    n = Counter(f["severity"] for f in res["findings"])
    print(f"{len(res['index'])} index rows, {len(res['io'])} I/O signals, "
          f"{n['Error']} errors, {n['Warning']} warnings -> {a.out}")
    return 1 if a.strict and n["Error"] else 0


if __name__ == "__main__":
    sys.exit(main())
