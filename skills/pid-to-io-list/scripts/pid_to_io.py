#!/usr/bin/env python3
"""P&ID (JSON) and data sheets -> Instrument Index -> I/O List -> check report.

    python3 pid_to_io.py sheet1_model.json sheet2_model.json --out out/
    python3 pid_to_io.py *_model.json --index out/instrument_index.xlsx --out out/
    python3 pid_to_io.py --index out/instrument_index.xlsx --out out/
    python3 pid_to_io.py --index out/instrument_index.xlsx --assign --out out/
    python3 pid_to_io.py --cause-effect --out out/ sheet1_model.json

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

VERSION = "1.6.3"
HERE = os.path.dirname(os.path.abspath(__file__))

INDEX_COLS = [
    "tag", "loop_number", "measured_variable", "function", "service_description",
    "instrument_type", "pid_drawing", "line_or_equipment", "location", "datasheet_no",
    "installation_detail_no", "location_plan_no", "range_min", "range_max", "range_units",
    "alarm_LL", "alarm_L", "alarm_H", "alarm_HH", "system", "sif_id", "sil_from_lopa",
    "hazardous_area", "protection_concept", "status", "revision",
    # added in data model v1.1: what the I/O List needs and the index did not hold
    "io_signals", "signal_spec", "fail_position", "contact", "redundancy", "alarm_priority", "alarm_class",
    "also_used_by", "sharing_justification",
    # added in data model v1.3: columns that issued I/O lists have in common
    "set_point", "power_supply", "segment", "interlock", "remarks"]
IO_COLS = [
    "no", "io_tag", "instrument_tag", "loop_number", "service_description", "signal_description",
    "instrument_type", "line_or_equipment", "pid_drawing", "from", "to",
    "signal_type", "signal_spec", "power_supply", "direction",
    "system", "is_circuit", "fail_position", "contact", "redundancy",
    "range_min", "range_max", "range_units", "alarm_LL", "alarm_L", "set_point", "alarm_H", "alarm_HH",
    "alarm_priority", "alarm_class", "interlock", "segment", "cabinet", "rack", "slot", "channel", "cable_no", "remarks"]
SUMMARY_COLS = ["system", "signal_type", "is_circuit", "used", "spare", "total"]

# Refreshed from the P&ID on every run; every other column belongs to the engineer.
PID_OWNED = ["loop_number", "measured_variable", "function", "pid_drawing",
             "line_or_equipment", "location", "status", "revision", "also_used_by", "interlock"]
# Drafted by the tool, kept once the engineer has changed them.
DRAFTED = ["service_description", "instrument_type", "system", "io_signals",
           "fail_position", "redundancy"]
ALARMS = ["alarm_LL", "alarm_L", "alarm_H", "alarm_HH"]
# RTD, TC and PULSE need cards of their own; SL is a serial, fieldbus or network signal: listed and counted, but it takes no channel.
SIGNAL_TYPES = {"AI": "Input", "RTD": "Input", "TC": "Input", "PULSE": "Input", "DI": "Input", "AO": "Output", "DO": "Output",
                "SL": "Serial"}
ANALOG_IN = ("AI", "RTD", "TC", "PULSE")
MEANING = {"RUN": "Running", "FLT": "Fault / tripped", "REM": "Remote selected", "START": "Start command",
           "STOP": "Stop command", "TRIP": "Trip command", "SPEED": "Speed reference", "OPEN": "Open command",
           "CLOSE": "Close command", "ZSO": "Open position", "ZSC": "Closed position", "POS": "Position feedback",
           "FWD": "Start forward", "REV": "Start reverse", "RUNF": "Running forward", "RUNR": "Running reverse",
           "CMD": "Start / stop command", "COM": "Data link"}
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
    if not m:                                           # a loop that starts with a letter: HS-R11, PI-A1
        m = re.match(r"^(?:\d+-)?([A-Z]{1,5})[-_ ]([A-Z]{1,2}\d+[A-Z0-9-]*)$", str(tag or "").strip())
    return (m.group(1), m.group(2) or "") if m else ("", "")


def letters(func):
    """Measured variable (with its modifier) and succeeding letters."""
    if not func or func in MNEMONIC or func == "I":
        return "", func or ""
    if func.startswith("SZ"):                           # S = safety modifier in front of a position
        return "Z", func[2:]
    if len(func) > 2 and func[1] in "DFQJK":
        return func[:2], func[2:]
    if func.startswith(("PSV", "TSV", "PSE")):           # S = safety modifier
        return func[:2], func[2:]
    return func[:1], func[1:]


def role(func, kind, loc):
    """What the device is, for the default signal mapping."""
    if kind in ("control_valve", "onoff_valve", "relief", "regulator", "motor", "solenoid"):
        return kind
    if loc in SOFTWARE:
        return "software"
    mv, f = letters(func)
    if "S" in f:
        return "switch"
    if "T" in f:
        return "transmitter"
    if "Y" in f:
        return "relay"
    if f.endswith("E"):
        return "element"
    if mv == "S" and f in ("C", "IC"):
        return "speed"
    if "C" in f:
        return "local_controller"
    if any(c in f for c in "IGLWRO"):
        return "indicator"
    return "unknown"


# --------------------------------------------------------------------- readers
class Sheetset:
    """Both input formats reduced to devices and signals."""

    def __init__(self):
        self.dev, self.sig, self.notes, self.texts = {}, [], [], []      # texts: notes printed on the P&ID
        self.kind = {}                                  # (a, b) -> signal kind as drawn (electric, software, ...)

    def note(self, sev, tag, text):
        if (sev, tag, text) not in self.notes:
            self.notes.append((sev, tag, text))

    def add(self, key, **kw):
        self.dev[key] = dict({"tag": "", "func": "", "loop": "", "kind": "instrument",
                              "loc": "Field", "electric": False, "fail": "", "on": "", "at": "", "alarms": "",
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
    S.texts += [(base["drawing"], t) for t in m.get("notes", [])]
    for s in m["signals"]:
        S.sig.append((key(s["a"]), key(s["b"])))
        S.kind[(key(s["a"]), key(s["b"]))] = s.get("kind") or ""


def read_graph(g, S, src):
    """claude-pid-generator P&ID reader: graph.json (pid-graph/1)"""
    N = {n["id"]: n for n in g["nodes"]}
    sheets = {s["page"]: s for s in g.get("sheets", [])}
    status = {"issued for design": "IFD", "issued for construction": "IFC",
              "issued for review": "IFR"}
    kinds = {"control_valve": "control_valve", "on_off_valve": "onoff_valve",
             "motor_operated_valve": "onoff_valve", "solenoid_valve": "solenoid",
             "relief_valve": "relief", "rupture_disc": "relief", "regulator": "regulator"}
    locs = {"field": "Field", "dcs": "DCS", "plc": "PLC", "sis": "SIS", "local": "Local panel",
            "behind": "Main panel (behind)", "panel": "Main panel"}
    label = lambda i: (N[i].get("tag") or N[i].get("name") or "") if i in N else ""
    on, joints = {}, set()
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
            if n["type"] == "Instrument" and (not n.get("tag") or n["tag"].strip().upper() == "I"):
                joints.add(i)                           # interconnect or unnumbered interlock diamond
                continue
            if not n.get("tag"):
                S.note("Warning", "(no tag)", f"{n.get('kind')} {i} has no tag: not in the index")
                continue
            func, loop = split_tag(n["tag"])
            t = on.get(i, "")
            al = at.get("alarms") or ""
            S.add((src, i), tag=n["tag"], func=func or at.get("isa_letters") or "",
                  loop=loop or at.get("loop") or "", kind=kind,
                  loc=locs.get(at.get("location"), "Field") if kind == "instrument" else "Field",
                  electric=n.get("kind") == "motor_operated_valve", fail=at.get("fail_position") or "", on=label(t),
                  at=(N.get(t, {}).get("name") or "") if N.get(t, {}).get("type") == "Equipment" else "",
                  alarms="/".join(al) if isinstance(al, list) else al,
                  extra=", ".join(str(at[k]) for k in ("set", "size", "case") if at.get(k)), **base(n))
    lines = [(e["source"], e["target"]) for e in g["edges"] if e["type"] == "SIGNAL_TO"]
    kind = {(e["source"], e["target"]): (e.get("attributes") or {}).get("kind") or e.get("kind") or ""
            for e in g["edges"] if e["type"] == "SIGNAL_TO"}
    if any(j in ab for ab in lines for j in joints):    # a joint has no number, so it is no device: join what it joins
        S.note("Warning", "(no number)", f"{len(joints)} signal symbol(s) without a number: read as a junction of the signals. "
               "If it is an interlock, number it on the P&ID so that it gets its own row and its cause and effect")
    system = lambda i: (N[i].get("attributes") or {}).get("location") in ("dcs", "plc", "sis")
    takes = lambda i: N[i]["type"] in ("Equipment", "Component") or (
        N[i]["type"] == "Instrument" and re.search("[CYVK]", letters(split_tag(N[i].get("tag") or "")[0] or "")[1] or ""))
    for j in joints:
        # Every line that meets a junction is joined to every other one, whichever way the reader drew it:
        # what was drawn into and out of it is kept, and a control system and a field device meeting there
        # are joined the way the signal runs (sensor or switch to the system, system to what it drives).
        a, b = [x for x, y in lines if y == j and x != j], [y for x, y in lines if x == j and y != j]
        lines = [(x, y) for x, y in lines if j not in (x, y)]
        pairs = [(x, y) for x in dict.fromkeys(a) for y in dict.fromkeys(b) if x != y]
        every = list(dict.fromkeys(a + b))
        for x in every:
            for y in every:
                if x == y or (x, y) in pairs or (y, x) in pairs:
                    continue
                if system(y) and not system(x) and not takes(x):
                    pairs.append((x, y))
                elif system(x) and not system(y) and takes(y):
                    pairs.append((x, y))
                elif not system(x) and not system(y) and N[y]["type"] == "Equipment" and N[x]["type"] != "Equipment":
                    pairs.append((x, y))
        lines += [p for p in pairs if p not in lines]
        for x, y in pairs:
            kind.setdefault((x, y), kind.get((x, j)) or kind.get((j, y)) or "")
    for a, b in lines:
        for i in (a, b):
            n = N[i]
            if n["type"] == "Equipment" and (src, i) not in S.dev:
                t = n.get("tag") or "M-" + re.sub(r"\W+", "-", str(n.get("name") or i)).strip("-").upper()
                if not n.get("tag"):
                    S.note("Warning", t, f"{n.get('name') or i} has no tag on the P&ID: motor row named {t}, give it its real tag")
                S.add((src, i), tag=t, kind="motor", on=t, at=n.get("name") or "", **base(n))
        S.sig.append(((src, a), (src, b)))
        S.kind[((src, a), (src, b))] = kind.get((a, b), "")
    for i, n in N.items():
        if n["type"] == "Equipment" and (src, i) not in S.dev and re.search(
                "pump|compressor|blower|fan|agitator", n.get("kind") or ""):
            S.note("Warning", n.get("tag") or n.get("name") or i, "no signal to this machine and the reader does not record its "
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
def connect(S):
    """Devices (repeated bubbles of one shared function are one) and the signals between them."""
    ident, group = {}, {}
    for k, d in S.dev.items():
        ident[k] = ("fn", d["tag"], d["loc"]) if d["loc"] in SOFTWARE or d["kind"] == "motor" else k
        group.setdefault(ident[k], []).append(d)
    D = {i: g[0] for i, g in group.items()}
    out, inn, link = defaultdict(set), defaultdict(set), defaultdict(set)
    for a, b in S.sig:
        if a in ident and b in ident:
            out[ident[a]].add(ident[b])
            inn[ident[b]].add(ident[a])
            x, y = ident[a], ident[b]
            # A data link drawn between two programmable controllers (each diamond-in-square bubble is a
            # controller of its own) is a communication port at each end. Software links between functions
            # of one DCS or between DCS and SIS bubbles are configuration, not I/O.
            if S.kind.get((a, b)) == "software" and D[x]["loc"] == "PLC" == D[y]["loc"] and D[x]["tag"] != D[y]["tag"]:
                link[x].add(D[y]["tag"])
                link[y].add(D[x]["tag"])
        else:
            S.note("Warning", "(signal)", "a signal starts or ends on something that is not an instrument")
    return D, group, out, inn, link


def build_index(S, cfg):
    """One draft row per device. Bubbles of one shared function (DCS, PLC, SIS)
    repeated on the drawings are one device; a physical device drawn twice under
    one tag stays two rows, so C2 reports it."""
    D, group, out, inn, link = connect(S)
    drawn = cfg.get("io_scope") == "drawn"
    S.probable = getattr(S, "probable", [])

    soft = lambda i: D[i]["loc"] in SOFTWARE
    final = lambda i: D[i]["kind"] in ("control_valve", "onoff_valve", "solenoid", "motor")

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

    def network(i):
        """Everything the drawn signals join to i, in either direction."""
        seen, todo = {i}, [i]
        while todo:
            for j in (out[todo[-1]] | inn[todo.pop()]) - seen:
                seen.add(j)
                todo.append(j)
        return seen

    def local(i):
        """Signals are drawn, but they never meet a control system: hard-wired start/stop, no I/O."""
        net = network(i)
        return len(net) > 1 and any(D[j]["kind"] == "motor" for j in net) and not any(soft(j) for j in net)

    def status_of(i):
        """Run and fault contacts of motor i that the P&ID draws with tags of their own (YS, XS, ...)."""
        hit = {j for j in network(i) if not soft(j) and D[j]["kind"] == "instrument" and D[j]["func"][:1] in "XY"
               and "S" in D[j]["func"][1:]}
        m = re.search(r"(\d+)([A-Z]?)$", D[i]["tag"])          # PU-1 takes 1, 1A and 1B; P-101A takes 101A and 101A1 only
        return {j for j in hit if m and re.fullmatch(
            f"0*{int(m.group(1))}{m.group(2) + r'[0-9]?' if m.group(2) else '[A-Z]?'}", D[j]["loop"])}

    sys_of = lambda i: "SIS" if D[i]["loc"] == "SIS" else "BPCS"
    controls = lambda i: "C" in letters(D[i]["func"])[1] or reaches_final(i)
    tags = lambda s: ", ".join(sorted(D[j]["tag"] for j in s))
    rows = []
    for i, d in D.items():
        if soft(i) and any(not soft(j) and D[j]["tag"] == d["tag"] for j in inn[i]):
            continue                                    # the function a field device reports to under its own tag
        r = dict.fromkeys(INDEX_COLS, "")
        mv, fn = letters(d["func"])
        ro = role(d["func"], d["kind"], d["loc"])
        rem, sigs, system, also = [], "", "", ""
        if ro == "speed" and not any(D[j]["kind"] == "motor" for j in out[i]):
            ro = "local_controller"
        if d["func"] in cfg["emergency_stop"]:
            ro = "switch"
        gets, gives = any(soft(j) for j in inn[i]), {D[j]["kind"] for j in out[i]}
        if ro == "relay" and "control_valve" in gives:
            ro = "converter"                            # I/P converter with its own tag: it takes the AO of the valve
        elif ro == "switch" and gets and "motor" in gives:
            ro = "contact"                              # output contact to the starter (MXS, XSD), not a sensor
        elif d["kind"] == "instrument" and not soft(i) and gets and not out[i] and re.search(
                "A|L$", letters(d["func"])[1]) and ro not in ("transmitter", "element"):
            ro = "annunciator"                          # lamp or horn driven by the system
        near = shared(i, inn if final(i) or ro in ("speed", "converter", "contact", "annunciator") else out)
        sis = {j for j in near if sys_of(j) == "SIS"}
        bpcs = near - sis
        if ro == "software":
            system = sys_of(i)
            if link[i]:
                peers = sorted(link[i])
                sigs = "; ".join(f"COM{n + 1 if len(peers) > 1 else ''}:SL" for n in range(len(peers)))
                rem.append("data link to " + ", ".join(peers))
            if system == "BPCS" and reaches_final(i) and any(D[j]["loc"] == "SIS" for j in inn[i]):
                also = "SIS"
                rem.append(f"in the trip path of {tags(j for j in inn[i] if D[j]['loc'] == 'SIS')}")
        elif ro == "motor":
            system = cfg["motor_system"]
            sigs = cfg["signals"]["motor"] + (f"; {cfg['signals']['motor_trip']}" if sis else "")
            if sis:
                rem.append(f"tripped by {tags(sis)}")
            if any(soft(j) and role(D[j]["func"], D[j]["kind"], "Field") == "speed" for j in inn[i]):
                sigs += f"; {cfg['signals']['motor_speed']}"
            cut = {j for j in inn[i] if D[j]["kind"] == "instrument" and not soft(j) and any(D[k]["loc"] == "SIS" for k in inn[j])
                   and "S" in letters(D[j]["func"])[1]}
            if cut:                                     # the trip contact has a tag of its own
                sigs = "; ".join(p for p in sigs.split("; ") if not p.startswith("TRIP"))
                rem.append(f"trip contact {tags(cut)}")
            own = status_of(i)
            if own:                                     # drawn with their own tags: not counted again
                drop = ("RUN", "FLT")[:len(own)]
                sigs = "; ".join(p for p in sigs.split("; ") if p.split(":")[0].strip() not in drop)
                rem.append(f"status {tags(own)}")
            if local(i):
                sigs = ""
                rem.append("local start/stop only, no control system on the P&ID")
                S.note("Info", d["tag"], "hard-wired to its local switches, no signal to a control system drawn: no I/O generated")
            elif drawn:
                # Only what the P&ID draws: one command for a line from a control system to the machine
                # (direct or through a junction), plus a drawn trip or speed signal. The rest of the motor
                # typical is listed as probable, not as I/O.
                direct = {j for j in inn[i] if soft(j)}
                typical = sigs
                if direct:
                    keep = ["CMD:DO"] + [p for p in sigs.split("; ") if p.split(":")[0] in ("TRIP", "SPEED")
                                         and (p.split(":")[0] != "SPEED" or any(soft(j) and role(D[j]["func"], D[j]["kind"], "Field")
                                                                                == "speed" for j in direct))]
                    sigs = "; ".join(keep)
                else:
                    drive = sorted(D[j]["tag"] for j in inn[i] if not soft(j))
                    sigs = ""
                    if drive:
                        rem.append(f"commanded through {', '.join(drive)}: its I/O is listed under that tag")
                left = [p for p in typical.split("; ") if p and p not in sigs.split("; ")]
                if left:
                    S.probable.append((d["tag"], "; ".join(left), "motor typical, not drawn on the P&ID"))
        elif ro in ("relief", "regulator"):
            rem.append(d["extra"] or "self-acting, no signal")
        else:
            system = "SIS" if sis else "BPCS" if bpcs else ""
            electric = ro == "onoff_valve" and (d["electric"] or d["func"] == "MOV")
            sigs = cfg["signals"]["motor_valve" if electric else ro] if electric or ro in cfg["signals"] else ""
            if sigs and local(i):
                sigs = ""
                rem.append("hard-wired, no control system on the P&ID")
            if sis and any(controls(j) for j in bpcs):
                also = "BPCS"
                rem.append(f"SIS: {tags(sis)}; BPCS: {tags(j for j in bpcs if controls(j))}")
            elif sis:
                rem.append(f"SIS: {tags(sis)}")
            if ro == "onoff_valve" and sigs:            # solenoid and position switches with tags of their own
                parts = [p.strip() for p in sigs.split(";") if p.strip()]
                sol = {j for j in inn[i] if D[j]["kind"] == "solenoid"}
                zs = {j for j in D if D[j]["on"] == d["tag"] and D[j]["kind"] == "instrument"
                      and not soft(j) and re.search("ZS", D[j]["func"])}
                if sol:
                    parts = [p for p in parts if not p.split(":")[-1].strip().startswith("DO")]
                    rem.append(f"solenoid {tags(sol)}")
                if zs:
                    parts = [p for p in parts if p.split(":")[0].strip() not in ("ZSO", "ZSC")]
                    rem.append(f"position switches {tags(zs)}")
                sigs = "; ".join(parts)
            conv = {j for j in inn[i] if not soft(j) and D[j]["kind"] == "instrument"
                    and role(D[j]["func"], D[j]["kind"], D[j]["loc"]) == "relay"} if ro == "control_valve" else set()
            if conv:
                sigs = ""
                rem.append(f"converter {tags(conv)}")
            if ro == "element" and near:
                sigs = cfg["signals"]["transmitter"]
                rem.append("sensor wired direct: write RTD or TC in io_signals if it goes to such a card")
            if ro == "indicator" and near:
                S.note("Warning", d["tag"], "indicator with a signal to a shared function: "
                       "no I/O generated, check the function letters")
            if d["func"] in cfg["emergency_stop"] and bpcs:
                S.note("Warning", d["tag"], f"C32: emergency stop drawn to {tags(bpcs)} in the BPCS: hard-wire the stop itself, "
                       "this input can only report it")
            if ro in ("unknown", "local_controller"):
                S.note("Warning", d["tag"], f"no default signal mapping for '{d['func']}': "
                       "fill io_signals in the index")
            if sigs and not near and drawn:
                S.probable.append((d["tag"], sigs, "no signal to a control system drawn"))
                rem.append(f"probable I/O {sigs}: no signal to a control system drawn, confirm")
                sigs = ""
            elif sigs and not near:
                S.note("Warning", d["tag"], "generates I/O but no signal to or from a shared function is "
                       "drawn on the P&ID: system left blank")
        what = VARIABLE.get(mv[:1], "")
        kind_name = {"control_valve": "Control valve", "onoff_valve": MNEMONIC.get(d["func"], "On/off valve"),
                     "relief": "Relief valve", "regulator": "Self-acting regulator",
                     "motor": "Motor (MCC interface)", "software": f"{d['loc']} function",
                     "transmitter": f"{what} transmitter", "switch": f"{what} switch",
                     "indicator": f"{what} {'gauge glass' if fn == 'G' and mv == 'L' else 'indicator'}",
                     "speed": "Speed control station", "converter": "I/P converter", "contact": "Output contact to the starter",
                     "annunciator": "Alarm or lamp on the panel", "relay": "Relay / converter", "solenoid": "Solenoid valve", "element": f"{what} element"}.get(ro, "")
        if ro == "software" and d["func"] == "I":
            kind_name = f"Interlock ({d['loc']} logic)"
        at = f"{d['at']} ({d['on']})" if d["at"] and d["at"] != d["on"] and d["on"] not in d["at"] \
            else d["at"] or (f"line {d['on']}" if d["on"] and d["kind"] != "motor" and not split_tag(d["on"])[1] else d["on"])
        head = {"control_valve": f"{what} control valve", "motor": "Motor",
                "relief": f"{what} relief"}.get(ro, what or kind_name)
        r.update(tag=d["tag"], loop_number=d["loop"], measured_variable=mv, function=fn,
                 instrument_type=kind_name.strip()[:1].upper() + kind_name.strip()[1:],
                 service_description=f"{head}, {at}".strip(", ") if at else "",
                 pid_drawing="; ".join(sorted({x["drawing"] for x in group[i]})),
                 line_or_equipment=d["on"], location=d["loc"] if ro != "motor" else "Field",
                 system=system, status=d["status"], revision=d["rev"], io_signals=sigs or "none",
                 fail_position=d["fail"], also_used_by=also, remarks="; ".join(rem),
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
                if c in ("system", "io_signals", "fail_position") and not blank(n[c]) and str(v) != str(n[c]):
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
        m = re.match(r"^(?:([A-Za-z0-9]+)\s*:\s*)?(AI|AO|DI|DO|RTD|TC|PULSE|SL)(?:\s*@\s*(\S+))?$", part)
        if not m:
            raise ValueError(f"cannot read '{part}'; write e.g. 'AI', 'RTD' or 'DO; ZSO:DI; ZSC:DI@SIS'")
        out.append((m.group(1) or "", m.group(2), m.group(3) or ""))
    return out


def is_circuit(protection):
    """IS / non-IS, or TBD while the protection concept is open: an open item is
    never counted as non-IS."""
    if open_item(protection):
        return "TBD"
    return "IS" if re.match(r"^\s*(Ex\s*)?i[abc]?\b", str(protection), re.I) else "non-IS"


def meaning(r, suffix, typ):
    """What this one signal says or does: the rows of one motor or valve differ only here."""
    if suffix:
        return MEANING.get(suffix.upper(), suffix)
    kind = str(r["instrument_type"]).lower()
    if typ in ANALOG_IN:
        return "Measured value"
    if typ == "AO":
        return "Speed reference" if "speed" in kind else "Valve position" if "valve" in kind or "converter" in kind else "Output"
    if typ == "DO":
        return "Trip command" if "starter" in kind else "Alarm / lamp" if "lamp" in kind else "Open / close command" if "valve" in kind else "Command"
    if typ == "DI":
        m = re.search(r"(HH|LL|H|L)$", str(r["function"]))
        return {"HH": "High-high", "LL": "Low-low", "H": "High", "L": "Low"}[m.group(1)] + " contact" if m else "Contact"
    return "Serial data"


def contact(r, suffix):
    """NO or NC of this contact: 'NC' for the device itself, 'RUN:NO; FLT:NC' for the contacts of one motor or valve."""
    v = str(r["contact"] or "")
    if ":" in v:
        return {k.strip().upper(): x.strip() for k, x in (p.split(":", 1) for p in re.split(r"[;,]", v) if ":" in p)}.get(suffix.upper(), "")
    return "" if suffix else v


def power(r, suffix, typ, cfg, motor):
    if not suffix and not blank(r["power_supply"]):
        return r["power_supply"]
    if typ == "AI" and str(r["measured_variable"])[:1] == "A":   # analysers mostly have a supply of their own
        return "TBD"
    return cfg["power_supply"].get("motor " + typ if motor else typ, "")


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
        locks = [p.strip() for p in str(r["interlock"] or "").split(",") if p.strip()]
        for suffix, typ, system in sigs:
            out, main = SIGNAL_TYPES[typ] == "Output", not suffix
            here, there = "MCC" if motor else r["location"], system or r["system"]
            own = {c: r[c] for c in ("range_min", "range_max", "range_units", "set_point", *ALARMS)} if main and not out else {}
            if typ in ANALOG_IN and main:               # open, not forgotten
                own.update({c: "TBD" for c in ("range_min", "range_max", "range_units") if blank(own[c])})
            if typ == "AO":                             # the output itself runs over the full stroke or speed
                own = dict(zip(("range_min", "range_max", "range_units"), cfg["output_range"]))
            rows.append(dict(dict.fromkeys(IO_COLS, ""), **{
                "no": len(rows) + 1, "io_tag": f"{r['tag']}-{suffix}" if suffix else r["tag"],
                "instrument_tag": r["tag"], "loop_number": r["loop_number"], "signal_type": typ,
                "service_description": r["service_description"], "pid_drawing": r["pid_drawing"],
                "signal_description": meaning(r, suffix, typ), "instrument_type": r["instrument_type"],
                "line_or_equipment": r["line_or_equipment"], "power_supply": power(r, suffix, typ, cfg, motor),
                "interlock": ", ".join(p.split("@")[0] for p in locks if main or (out and suffix != "SPEED" and (
                    ("@SIS" in p) == ((system or r["system"]) == "SIS")))),
                "from": there if out else here, "to": here if out else there, **own,
                "signal_spec": r["signal_spec"] if not suffix and not blank(r["signal_spec"])
                else cfg["signal_spec"].get("motor " + typ if motor else typ, cfg["signal_spec"][typ]),
                "direction": SIGNAL_TYPES[typ], "system": system or r["system"],
                "is_circuit": "non-IS" if motor and open_item(r["protection_concept"])
                else is_circuit(r["protection_concept"]),
                "fail_position": r["fail_position"] if out else "", "contact": contact(r, suffix) if typ == "DI" else "",
                "segment": r["segment"] if typ == "SL" else "",
                "redundancy": r["redundancy"] if not system or system == r["system"] else "",
                "alarm_priority": r["alarm_priority"] if main and not out else "",
                "alarm_class": r["alarm_class"] if main and not out else "",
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
ANALOG = re.compile(r"(^|;)\s*(AI|RTD|TC|PULSE)\b")          # a measured value needs a range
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
    "C8": ("Every alarm set point has a priority and class", "ANSI/ISA-18.2-2016 9.2.1"),
    "C9": ("Data sheets and index agree", "Project; data sheet forms per ISA-20-1981, ISA-TR20.00.01"),
    "C30": ("A trip switch opens its circuit at the trip", "Good practice: Kuphaldt, Electric Circuits IV, 6.5"),
    "C31": ("Bus devices have a segment and the segment is not overloaded", "Project; 32 per segment: SAMSON L454EN"),
    "C32": ("An emergency stop does not depend on the control system", "Good practice: Bryan, Programmable Controllers, ch. 11 and 20")}


def run_checks(index, io, summary, bad, cfg, clashes=()):
    F = [dict(zip(("check", "severity", "item", "finding"), c)) for c in clashes]
    add = lambda c, sev, tag, text: F.append({"check": c, "severity": sev, "item": tag, "finding": text})
    is_motor = lambda r: str(r["instrument_type"]).lower().startswith("motor (")
    for r in index:
        tag = r["tag"]
        if blank(r["loop_number"]) and not is_motor(r):
            add("C1", "Error", tag, "no loop number")
        if r["location"] not in SOFTWARE and not is_motor(r):
            miss = [c for c in ("service_description", "pid_drawing", "datasheet_no",
                                "installation_detail_no", "location_plan_no") if blank(r[c])]
            if ANALOG.search(str(r["io_signals"])):
                miss += [c for c in ("range_min", "range_max", "range_units") if blank(r[c])]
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
    di = [r for r in io if r["signal_type"] == "DI"]
    no = [r for r in di if blank(r["contact"])]
    if no:
        add("IO", "Info", "DI", f"{len(no)} of {len(di)} digital inputs without NO or NC: it comes from "
            "the data sheets and the MCC interface")
    for r in index:                                     # contact at rest = no pressure, level, flow, heat
        m = re.search(r"S(HH|LL|H|L)$", str(r["function"]))
        kind = str(r["contact"] or "").strip().upper()
        trips = not blank(r["interlock"]) or r["system"] == "SIS"
        if m and trips and r["measured_variable"][:1] not in ("Z", "G", "H") and kind in ("NO", "NC") \
                and kind != ("NC" if m.group(1)[0] == "H" else "NO"):
            add("C30", "Warning", r["tag"], f"{kind} contact on a {m.group(1)} trip: it closes at the trip, so a broken wire "
                f"is not seen. {'NC' if kind == 'NO' else 'NO'} opens at the trip")
    seg = defaultdict(set)
    for r in io:
        if r["signal_type"] == "SL":
            seg[str(r["segment"] or "").strip()].add(r["instrument_tag"])
    for s, tags in sorted(seg.items()):
        if not s:
            add("C31", "Warning", ", ".join(sorted(tags)), "serial or bus signal without a segment or link number")
        elif len(tags) > cfg["segment_devices"]:
            add("C31", "Error", s, f"{len(tags)} devices on one segment, the limit in the config is {cfg['segment_devices']}")
        else:
            add("C31", "Info", s, f"{len(tags)} devices. In a hazardous area the power supply of the segment allows fewer: check it")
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
        raw = []
        for ws in load_workbook(path, data_only=True).worksheets:
            raw = [["" if v is None else v for v in r] for r in ws.iter_rows(values_only=True)]
            if any("tag" in r and "loop_number" in r for r in raw[:12]):
                break
    # the row with the field names: the first row of a CSV, a hidden row under the title block in Excel
    top = next((i for i, r in enumerate(raw[:12]) if "tag" in [str(v).strip() for v in r]), None)
    if top is None:
        raise SystemExit(f"{path}: no row with the field names ('tag', 'loop_number', ...). In the Excel "
                         "file it is a hidden row above the header: do not delete it")
    old = {"fail_or_normal_state": "fail_position"}      # name up to v1.6
    head = [old.get(str(h).strip(), str(h).strip()) for h in raw[top]]
    rows = []
    for r in raw[top + 1:]:
        if str(r[head.index("tag")]).strip() == "Tag no.":           # printed header under the names
            continue
        if any(not blank(v) for v in r):
            d = dict.fromkeys(INDEX_COLS, "")
            d.update({h: (str(v).strip() if isinstance(v, str) else v) for h, v in zip(head, r) if h in d})
            if str(d["fail_position"]).strip().upper() in ("NO", "NC") and blank(d["contact"]):
                d["fail_position"], d["contact"] = "", d["fail_position"]
            d["loop_number"], d["tag"] = str(d["loop_number"]), str(d["tag"])
            rows.append(d)
    return rows


def write_csv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:      # BOM: Excel reads UTF-8
        w = csv.DictWriter(fh, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def report(index, io, summary, findings, notes, cfg, log=(), assignment=None, checks=None,
           cause_effect=None, probable=()):
    n = Counter(f["severity"] for f in findings)
    esc = lambda s: str(s).replace("|", "\\|")
    L = ["# Check report", "",
         f"pid_to_io.py {VERSION}. {len(index)} index rows, {len(io)} I/O signals: "
         f"**{n['Error']} errors, {n['Warning']} warnings**.", "", "## Checks", "",
         "| Check | What | Errors | Warnings | Basis |", "|---|---|---|---|---|"]
    for c, (what, basis) in (checks or CHECKS).items():
        k = Counter(f["severity"] for f in findings if f["check"] == c)
        L.append(f"| {c} | {what} | {k['Error']} | {k['Warning']} | {basis} |")
    L += ["", "## Findings", "", "| Severity | Check | Item | Finding |", "|---|---|---|---|"]
    L += [f"| {f['severity']} | {f['check']} | {esc(f['item'])} | {esc(f['finding'])} |" for f in findings]
    if notes:
        L += ["", "## Notes from reading the P&ID and the index", "",
              "| Severity | Item | Note |", "|---|---|---|"]
        L += [f"| {s} | {esc(t)} | {esc(x)} |" for s, t, x in notes]
    if log:
        L += ["", "## Values taken from data sheets", "", "| Tag | Field | Value | Action | Source |",
              "|---|---|---|---|---|"]
        L += ["| " + " | ".join(esc(x[k]) for k in ("tag", "field", "value", "action", "source")) + " |"
              for x in log]
    L += ["", "## I/O count", "", "| System | Type | IS / non-IS | Used | Spare | Total |",
          "|---|---|---|---|---|---|"]
    L += [f"| {s['system']} | {s['signal_type']} | {s['is_circuit']} | {s['used']} | {s['spare']} "
          f"| {s['total']} |" for s in summary]
    if probable:
        L += ["", "## Probable I/O, not in the I/O List", "",
              "Scope 'drawn': the I/O List holds only signals the P&ID draws into a control system. "
              "These signals are likely but not drawn; confirm each one and add it in io_signals of the index.", "",
              "| Tag | Signals | Why not listed |", "|---|---|---|"]
        L += [f"| {esc(t)} | {esc(x)} | {esc(w)} |" for t, x, w in probable]
    pct = ", ".join(f"{k} {v} %" for k, v in cfg["spare_percent"].items())
    L += ["", f"Spare = used signals x spare percentage ({pct}), rounded up per row. Spare cabinet space "
          "is not included."]
    if assignment:
        L += ["", "## I/O assignment", "", f"Hardware: {assignment['hardware']['name']}.", "",
              "| System | Signals | Channels | Cards | Racks | I/O cabinets | Terminals | Marshalling cabinets |",
              "|---|---|---|---|---|---|---|---|"]
        L += ["| " + " | ".join(str(z[k]) for k in ("system", "used", "channels", "cards", "racks", "io_cabinets",
                                                    "terminals", "marshalling_cabinets")) + " |"
              for z in assignment["sizing"]]
    if cause_effect:
        rel = cause_effect["relations"]
        L += ["", "## Cause and effect", "", "| Interlock | System | Cause | Limit | Effect | Action |", "|---|---|---|---|---|---|"]
        L += ["| " + " | ".join(esc(x[k]) for k in ("logic", "system", "cause", "limit", "effect", "action")) + " |" for x in rel]
    L += ["", "Preliminary engineering data. SIL, area classification and set points are inputs, "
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
                if k == "document" and set(v) - set(cfg[k]):
                    raise SystemExit(f"{path}: unknown document field {sorted(set(v) - set(cfg[k]))}")
                cfg[k] = dict(cfg[k], **v) if isinstance(v, dict) else v
        if cfg["document"]["logo"]:
            cfg["document"]["logo"] = os.path.join(os.path.dirname(os.path.abspath(path)),
                                                   cfg["document"]["logo"])
    return cfg


def convert(pids, index_path=None, cfg=None, sheets=(), hardware=None, assignment=None,
            cause_effect=False, loops=False):
    """cause_effect: True for a matrix from the P&ID, or the path of the last issue to carry forward.
    loops: True for loop diagrams, or the path of the edited loop data.
    hardware: settings of io_assignment.load_hardware(); with it the signals get their channels.
    assignment: register of the last issue, whose positions are kept."""
    cfg = copy.deepcopy(cfg or load_config())
    if index_path and index_path.lower().endswith(".xlsx"):          # cover data of the edited index
        from epc_workbook import read_cover
        for k, v in read_cover(index_path).items():
            if not cfg["document"][k]:
                cfg["document"][k] = v
    import cause_effect as ce
    ce.set_logic(cfg["logic_letters"])
    S = read_pid(pids)
    old = read_table(index_path) if index_path else []
    draft = build_index(S, cfg) if pids else []
    index = merge(draft, old, S) if pids else copy.deepcopy(old)
    log, clashes = [], []
    if sheets:
        import datasheets
        log, clashes = datasheets.apply(index, datasheets.load(sheets), {r["tag"]: r for r in draft}, open_item)
    io, bad = build_io(index, cfg)
    if pids:                                            # which interlocks each device takes part in, from the drawn signals
        part = defaultdict(set)
        for x in ce.build(S, index, io)[0]["relations"]:
            for tag in [x["effect"]] + [s["instrument_tag"] for s in io if s["io_tag"] in str(x["output_signal"]).split("; ")] \
                    + [p.strip() for p in str(x["sensor"] or x["cause"]).split(";")]:
                part[tag].add((x["logic"], "@SIS" if x["system"] == "SIS" else ""))
        for r in index:
            r["interlock"] = ", ".join(a + b for a, b in sorted(part[r["tag"]]) if a != r["tag"])
        io, bad = build_io(index, cfg)
    wired = [s for s in io if s["signal_type"] != "SL"]
    summary = build_summary(io, cfg)
    res = {"index": index, "io": io, "summary": summary, "notes": S.notes, "cfg": cfg, "log": log,
           "probable": getattr(S, "probable", []),
           "findings": run_checks(index, io, summary, bad, cfg, clashes), "assignment": None, "cause_effect": None, "loops": None, "checks": dict(CHECKS)}
    more = []
    if hardware:
        import io_assignment
        res["assignment"], f = io_assignment.assign(index, wired, cfg, hardware, assignment)
        more += f
        res["checks"].update(io_assignment.CHECKS)
    if cause_effect:
        last = cause_effect if isinstance(cause_effect, str) else None
        if not pids and not last:
            raise SystemExit("the cause and effect matrix needs the P&ID JSON, or the last issue with --cause-effect")
        res["cause_effect"], f = ce.build(S, index, io, last, bool(pids))
        more += f
        res["checks"].update(ce.CHECKS)
    if loops:
        import loop_diagram as ld
        if not pids:
            raise SystemExit("loop diagrams need the P&ID JSON: it says how the functions of a loop are linked")
        res["loops"], f = ld.build(S, index, wired, loops if isinstance(loops, str) else None)
        more += f
        res["checks"].update(ld.CHECKS)
        for d in res["loops"]["data"]:
            next(s for s in io if s["_wire"] is d)["cable_no"] = d["field_cable"]
    for n in [n for n in S.notes if n[2].startswith("C32: ")]:
        S.notes.remove(n)
        more.append(("C32", n[0], n[1], n[2][5:]))
    if more:
        sev = {"Error": 0, "Warning": 1, "Info": 2}
        res["findings"] += [dict(zip(("check", "severity", "item", "finding"), f)) for f in more]
        res["findings"].sort(key=lambda f: (sev[f["severity"]], int(re.sub(r"\D", "", f["check"]) or 0), f["item"]))
    return res


def save(res, out):
    os.makedirs(out, exist_ok=True)
    p = lambda n: os.path.join(out, n)
    write_csv(p("instrument_index.csv"), INDEX_COLS, res["index"])
    write_csv(p("io_list.csv"), IO_COLS, res["io"])
    write_csv(p("io_summary.csv"), SUMMARY_COLS, res["summary"])
    with open(p("check_report.md"), "w", encoding="utf-8") as fh:
        fh.write(report(**{k: res[k] for k in ("index", "io", "summary", "findings", "notes", "cfg", "log", "probable",
                                               "assignment", "checks", "cause_effect")}))
    if res["assignment"]:
        import io_assignment
        write_csv(p("io_assignment.csv"), io_assignment.COLS, res["assignment"]["register"])
    if res["cause_effect"]:
        import cause_effect
        write_csv(p("cause_effect.csv"), cause_effect.COLS, res["cause_effect"]["relations"])
    if res["loops"]:
        import loop_diagram
        loop_diagram.save(res, out, [])
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        print("openpyxl is not installed: CSV files only (pip install openpyxl for Excel)")
        return
    import epc_workbook
    epc_workbook.write(res, p("instrument_index.xlsx"), p("io_list.xlsx"), PID_OWNED, DRAFTED, res["checks"],
                       p("io_assignment.xlsx"), p("cause_effect.xlsx"), p("loop_data.xlsx"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pid", nargs="*", help="model.json (P&ID generator) or graph.json (P&ID reader)")
    ap.add_argument("--index", help="edited Instrument Index (.xlsx or .csv) to carry forward")
    ap.add_argument("--datasheets", nargs="+", default=[], metavar="READINGS",
                    help="readings of the data sheets (.json, see DATASHEETS.md)")
    ap.add_argument("--config", help="project settings (.json) on top of config/default.json")
    ap.add_argument("--assign", action="store_true", help="assign the signals to cards, racks and cabinets")
    ap.add_argument("--hardware", help="card, rack and cabinet data (.json) on top of config/hardware-generic.json")
    ap.add_argument("--assignment", help="I/O assignment of the last issue (.xlsx or .csv): its positions are kept")
    ap.add_argument("--cause-effect", nargs="?", const=True, default=False, metavar="LAST",
                    help="cause and effect matrix; give the edited last issue (.xlsx or .csv) to carry it forward")
    ap.add_argument("--loops", nargs="?", const=True, default=False, metavar="LAST",
                    help="loop diagrams (PDF, SVG); give the edited loop data (.xlsx or .csv) to draw and keep it")
    ap.add_argument("--scope", choices=("typical", "drawn"),
                    help="typical (default): drawn signals plus the motor and valve typicals; "
                         "drawn: only the signals the P&ID draws into a control system, the rest listed as probable")
    ap.add_argument("--out", default="out", help="output folder (default: out)")
    ap.add_argument("--strict", action="store_true", help="exit code 1 when a check gives an error")
    a = ap.parse_args(argv)
    if not a.pid and not a.index:
        ap.error("give at least one P&ID JSON or --index")
    hw = None
    if a.assign or a.hardware or a.assignment:
        import io_assignment
        hw = io_assignment.load_hardware(a.hardware)
    cfg = load_config(a.config)
    if a.scope:
        cfg["io_scope"] = a.scope
    res = convert(a.pid, a.index, cfg, a.datasheets, hw, a.assignment, a.cause_effect, a.loops)
    save(res, a.out)
    n = Counter(f["severity"] for f in res["findings"])
    print(f"{len(res['index'])} index rows, {len(res['io'])} I/O signals, "
          f"{n['Error']} errors, {n['Warning']} warnings -> {a.out}")
    return 1 if a.strict and n["Error"] else 0


if __name__ == "__main__":
    sys.exit(main())
