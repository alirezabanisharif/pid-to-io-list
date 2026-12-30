"""Assign the signals of the I/O List to cards, racks and cabinets.

The result is a register of every channel, used or spare. Give it back with
--assignment on the next run: an assigned signal keeps its channel, a new one
takes an installed spare, and a removed one gives its channel free. See
IO_ASSIGNMENT.md for the rules and their basis.
"""
import csv
import json
import math
import os
import re
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
COLS = ["cabinet", "rack", "slot", "channel", "card_type", "system", "is_circuit", "io_tag",
        "service_description", "signal_spec", "state", "remarks"]
TYPES = ("AI", "RTD", "TC", "PULSE", "AO", "DI", "DO")
CHECKS = {
    "C10": ("Every I/O signal has one channel", "Project"),
    "C11": ("One system per rack; IS and non-IS on separate cards",
            "IEC 61511-1:2003 11.2.4; IEC 60079-11 6.2.1 for the terminals"),
    "C12": ("Redundant and spare devices are not on one card",
            "Common-mode failure of the input card: Instrument Engineers' Handbook (Liptak); "
            "IEC 61511-1:2003 9.5"),
    "C13": ("Installed spare channels and spare slots",
            "API RP 554:1995 2.4.5.9; project specification overrides"),
    "C14": ("No card is planned for signals with an open protection concept", "Project")}


def load_hardware(path=None):
    with open(os.path.join(HERE, "config", "hardware-generic.json"), encoding="utf-8") as fh:
        hw = json.load(fh)
    if path:
        with open(path, encoding="utf-8") as fh:
            for k, v in json.load(fh).items():
                if k not in hw:
                    raise SystemExit(f"{path}: unknown hardware setting '{k}'")
                if k == "channels":
                    for s, c in v.items():
                        hw[k][s] = dict(hw[k].get(s, hw[k]["default"]), **c)
                else:
                    hw[k] = dict(hw[k], **v) if isinstance(v, dict) else v
    for k in ("slots_per_rack", "racks_per_cabinet"):
        if int(hw[k]) < 1:
            raise SystemExit(f"hardware: {k} must be 1 or more")
    return hw


def spare_pct(cfg, system):
    return cfg["spare_percent"].get(system, cfg["spare_percent"]["default"])


def limit(n, pct):
    """Used positions out of n that leave pct % of the used ones as spare."""
    return max(1, math.floor(n * 100 / (100 + pct) + 1e-9))


class Card:
    def __init__(self, system, typ, circuit, size, cabinet="", rack="", slot=0, old=False):
        self.system, self.typ, self.circuit, self.size = system, typ, circuit, size
        self.cabinet, self.rack, self.slot, self.old = cabinet, rack, slot, old
        self.ch = {}                                    # channel number -> I/O signal

    @property
    def group(self):
        return self.system, self.typ, self.circuit

    @property
    def place(self):
        return f"{self.cabinet} {self.rack} slot {self.slot}"


def redundancy_sets(io, index):
    """io_tag -> names of the sets whose members must sit on different cards:
    A/B/C/D devices of one number, and voted devices of one SIF."""
    vote = {r["tag"]: (r["sif_id"], r["measured_variable"]) for r in index
            if str(r["sif_id"]).strip() and re.match(r"[12]oo[234]", str(r["redundancy"]))}
    out = {}
    for s in io:
        t, sets = str(s["instrument_tag"]), []
        m = re.match(r"^(.*\d)([A-D])$", t)
        if m:
            sets.append((m.group(1), m.group(2)))
        if t in vote:
            sets.append((vote[t], t))
        out[s["io_tag"]] = sets
    return out


def read_register(path):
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
            if any("io_tag" in r and "slot" in r for r in raw[:12]):
                break
    top = next((i for i, r in enumerate(raw[:12]) if "io_tag" in r and "slot" in r), None)
    if top is None:
        raise SystemExit(f"{path}: not an I/O assignment (no row with the field names)")
    head = [str(h).strip() for h in raw[top]]
    rows = []
    for r in raw[top + 1:]:
        d = {h: str(v).strip() for h, v in zip(head, r)}
        if not all(re.fullmatch(r"\d+(\.0)?", d.get(k, "")) for k in ("slot", "channel")):
            if d.get("io_tag") and rows:                     # before the first row: the printed header
                raise SystemExit(f"{path}: {d['io_tag']} has no valid slot and channel number")
            continue
        d["slot"], d["channel"] = int(float(d["slot"])), int(float(d["channel"]))
        rows.append(d)
    return rows


def assign(index, io, cfg, hw, old_path=None):
    """Returns the register, the cards and the findings; fills the I/O List in place."""
    F = []
    say = lambda c, sev, item, text: F.append((c, sev, item, text))
    size = lambda s, t: int(dict(hw["channels"]["default"], **hw["channels"].get(s, {}))[t])
    sets = redundancy_sets(io, index) if hw["separate_redundant"] else defaultdict(list)
    todo, seen = {}, Counter(s["io_tag"] for s in io)
    for s in io:
        if s["system"] in hw["systems"] and s["signal_type"] in TYPES and seen[s["io_tag"]] == 1:
            todo[s["io_tag"]] = s
        elif s["system"] == "Package":
            say("C10", "Info", s["io_tag"], "package signal: assigned by the package vendor")
        else:
            why = "tag used twice" if seen[s["io_tag"]] > 1 else "no system"
            say("C10", "Error", s["io_tag"], f"not assigned: {why}")
    grp = lambda s: (s["system"], s["signal_type"], s["is_circuit"])
    cards, placed = [], {}

    # 1. the register of the last issue: keep what is still right
    if old_path:
        by = defaultdict(list)
        for r in read_register(old_path):
            by[(r["cabinet"], r["rack"], r["slot"])].append(r)
        for (cab, rack, slot), rows in by.items():
            k = Counter((r["system"], r["card_type"], r["is_circuit"]) for r in rows).most_common(1)[0][0]
            if k[1] not in TYPES or k[0] not in hw["systems"]:
                raise SystemExit(f"{old_path}: {cab} {rack} slot {slot}: unknown system or card type {k[:2]}")
            c = Card(*k, size(k[0], k[1]), cab, rack, slot, old=True)
            if not 1 <= slot <= int(hw["slots_per_rack"]):
                say("C10", "Error", c.place, f"the rack has {hw['slots_per_rack']} I/O slots")
            here = {todo[r["io_tag"]]["is_circuit"] for r in rows if r["io_tag"] in todo
                    and grp(todo[r["io_tag"]])[:2] == k[:2]}
            if k[2] == "TBD" and len(here) == 1:         # protection concept settled for the whole card
                c.circuit = here.pop()
            cards.append(c)
            for r in rows:
                t = r["io_tag"]
                if not t:
                    continue
                if t not in todo:
                    say("C10", "Info", t, f"no longer in the I/O List: {c.place} ch {r['channel']} is spare again")
                elif t in placed:
                    say("C10", "Error", t, f"twice in the assignment: {placed[t][0].place} kept, "
                        f"{c.place} ch {r['channel']} dropped")
                elif grp(todo[t]) != c.group:
                    say("C10", "Warning", t, f"moved from {c.place}: the signal is {' '.join(grp(todo[t]))}, "
                        f"the card is {' '.join(c.group)}")
                elif not 1 <= r["channel"] <= c.size:
                    say("C10", "Error", t, f"{c.place} has no channel {r['channel']}: signal moved")
                elif r["channel"] in c.ch:
                    say("C10", "Error", t, f"{c.place} ch {r['channel']} is already taken: signal moved")
                else:
                    c.ch[r["channel"]] = todo[t]
                    placed[t] = (c, r["channel"])

    # 2. slots: spare slots of a new rack stay free, those of an existing rack may be used
    n_slot = int(hw["slots_per_rack"])
    old_racks = {(c.cabinet, c.rack) for c in cards}

    def new_card(g):
        c = Card(*g, size(g[0], g[1]))
        taken = defaultdict(set)
        for x in cards:
            if x.system == g[0]:
                taken[(x.cabinet, x.rack)].add(x.slot)
        for (cab, rack), used in sorted(taken.items()):
            if len(used) < (n_slot if (cab, rack) in old_racks else limit(n_slot, hw["spare_slot_percent"])):
                c.cabinet, c.rack = cab, rack
                c.slot = next(i for i in range(1, n_slot + 1) if i not in used)
                break
        else:
            n = 1 + max([int(re.sub(r"\D", "", r) or 0) for _, r in taken], default=0)
            c.cabinet = f"{g[0].replace('&', '')}-CAB-{(n - 1) // int(hw['racks_per_cabinet']) + 1:02d}"
            c.rack, c.slot = f"R{n:02d}", 1
        cards.append(c)
        return c

    def clash(c, s):
        mine = dict(sets[s["io_tag"]])
        return any(mine.get(k, m) != m for x in c.ch.values() for k, m in sets[x["io_tag"]])

    # 3. the rest: first card of the same system, type and circuit with room and no redundant partner
    order = {"IS": 0, "non-IS": 1, "TBD": 2}
    rest = [s for t, s in todo.items() if t not in placed]
    rest.sort(key=lambda s: (hw["systems"].index(s["system"]), order.get(s["is_circuit"], 3),
                             TYPES.index(s["signal_type"])))
    for s in rest:
        g = grp(s)
        for c in cards:
            room = c.size if c.old else limit(c.size, spare_pct(cfg, c.system))
            if c.group == g and len(c.ch) < room and not clash(c, s):
                break
        else:
            c = new_card(g)
        n = next(i for i in range(1, c.size + 1) if i not in c.ch)
        c.ch[n] = s
        placed[s["io_tag"]] = (c, n)
        if old_path:
            say("C10", "Info", s["io_tag"], f"new position: {c.place} ch {n}")

    for s in io:
        c, n = placed.get(s["io_tag"], (None, ""))
        if c and seen[s["io_tag"]] == 1:
            s.update(cabinet=c.cabinet, rack=c.rack, slot=c.slot, channel=n)
    cards.sort(key=lambda c: (hw["systems"].index(c.system) if c.system in hw["systems"] else 9,
                              c.cabinet, c.rack, c.slot))

    # 4. checks on the result, also for what was moved by hand
    racks = defaultdict(set)
    for c in cards:
        racks[(c.cabinet, c.rack)].add(c.system)
    for (cab, rack), sy in racks.items():
        if len(sy) > 1:
            say("C11", "Error", f"{cab} {rack}", f"{' and '.join(sorted(sy))} cards in one rack")
    for c in cards:
        members = defaultdict(set)
        for s in c.ch.values():
            for k, _ in sets[s["io_tag"]]:
                members[k].add(s["instrument_tag"])
        for k, m in members.items():
            if len(m) > 1:
                say("C12", "Error" if c.system == "SIS" else "Warning", ", ".join(sorted(m)),
                    f"on one {c.typ} card ({c.place}): one card failure takes out all of them")
        if c.circuit == "TBD" and c.ch:
            say("C14", "Warning", c.place, f"{c.typ} card, {len(c.ch)} used: protection concept still open. Fill it in the index "
                "before this layout is issued")
    for g, cs in groups(cards).items():
        used, tot = sum(len(c.ch) for c in cs), sum(c.size for c in cs)
        need = math.ceil(used * spare_pct(cfg, g[0]) / 100 - 1e-9)
        low = tot - used < need
        say("C13", "Warning" if low else "Info", " ".join(g),
            f"{len(cs)} card(s), {used} used + {tot - used} spare of {tot} channels"
            + (f": {need} spare needed" if low else ""))
    for sy in sorted({c.system for c in cards}):
        used = sum(c.system == sy for c in cards)
        tot = n_slot * len({(c.cabinet, c.rack) for c in cards if c.system == sy})
        need = math.ceil(used * hw["spare_slot_percent"] / 100 - 1e-9)
        low = tot - used < need
        say("C13", "Warning" if low else "Info", f"{sy} slots", f"{used} used + {tot - used} spare of {tot}"
            + (f": {need} spare needed" if low else ""))
    service = {r["tag"]: r["service_description"] for r in index}
    reg = []
    for c in cards:
        for n in range(1, c.size + 1):
            s = c.ch.get(n)
            reg.append({"cabinet": c.cabinet, "rack": c.rack, "slot": c.slot, "channel": n,
                        "card_type": c.typ, "system": c.system, "is_circuit": c.circuit,
                        "io_tag": s["io_tag"] if s else "", "state": "Used" if s else "Spare",
                        "service_description": service.get(s["instrument_tag"], "") if s else "",
                        "signal_spec": s["signal_spec"] if s else "", "remarks": ""})
    return {"register": reg, "cards": cards, "hardware": hw, "sizing": sizing(cards, hw)}, F


def groups(cards):
    g = defaultdict(list)
    for c in cards:
        g[c.group].append(c)
    return g


def sizing(cards, hw):
    """Racks and cabinets per system. All installed channels are wired to the terminals."""
    m, out = hw["marshalling"], []
    for sy in sorted({c.system for c in cards}, key=lambda s: hw["systems"].index(s) if s in hw["systems"] else 9):
        cs = [c for c in cards if c.system == sy]
        ch = sum(c.size for c in cs)
        iso = sum(c.size for c in cs if c.circuit in ("IS", "TBD"))
        rail = (ch * m["terminals_per_channel"] * m["terminal_width_mm"] + iso * m["isolator_width_mm"]) \
            * (1 + m["spare_space_percent"] / 100)
        out.append({"system": sy, "used": sum(len(c.ch) for c in cs), "channels": ch, "cards": len(cs),
                    "racks": len({(c.cabinet, c.rack) for c in cs}), "io_cabinets": len({c.cabinet for c in cs}),
                    "isolators": iso, "terminals": ch * m["terminals_per_channel"],
                    "rail_m": round(rail / 1000, 1),
                    "marshalling_cabinets": math.ceil(rail / m["rail_per_cabinet_mm"] - 1e-9)})
    return out


def write_xlsx(res, path, drawings):
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter as L
    import epc_workbook as e
    a, doc = res["assignment"], res["cfg"]["document"]
    num, hw = doc["assignment_number"], a["hardware"]
    wb = Workbook()
    wb.remove(wb.active)
    e.cover_sheet(wb, doc, "I/O ASSIGNMENT", num, doc["io_list_number"], drawings)

    tint = {"AI": "CFE2F3", "RTD": "CFE2F3", "TC": "CFE2F3", "PULSE": "CFE2F3", "AO": "D9EAD3", "DI": "FFF2CC", "DO": "F9D9C0"}
    ns = int(hw["slots_per_rack"])
    ws = wb.create_sheet("Cabinet Layout")
    ws.column_dimensions["A"].width = 17
    for i in range(2, ns + 2):
        ws.column_dimensions[L(i)].width = 22
    e.title_block(ws, doc, "CABINET LAYOUT", num, ns + 1)
    r = 5
    cabs = []
    for c in a["cards"]:
        if c.cabinet not in cabs:
            cabs.append(c.cabinet)
    for cab in cabs:
        mine = [c for c in a["cards"] if c.cabinet == cab]
        e.span(ws, r, 1, r, ns + 1, f"{cab}   ({mine[0].system})", e.F(11, True, "FFFFFF"), e.mid(), e.NAVY)
        ws.row_dimensions[r].height = 22
        r += 1
        for i, h in enumerate(["Rack"] + [f"Slot {n}" for n in range(1, ns + 1)], 1):
            e.put(ws, r, i, h, e.F(8, True), e.mid("center"), e.PLAIN, e.BOX)
        for rack in sorted({c.rack for c in mine}):
            r += 1
            at = {c.slot: c for c in mine if c.rack == rack}
            e.put(ws, r, 1, rack, e.F(11, True, e.NAVY), e.mid("center"), None, e.BOX)
            for n in range(1, ns + 1):
                c = at.get(n)
                e.put(ws, r, n + 1, f"{c.typ}\n{c.circuit}\n{len(c.ch)} of {c.size} used" if c else "spare slot",
                      e.F(9, bool(c), "000000" if c else e.MUTED), e.mid("center"),
                      tint.get(c.typ) if c else None, e.BOX)
            ws.row_dimensions[r].height = 58
        r += 2
    e.page(ws, doc, num)

    head = [("POSITION", [("cabinet", "Cabinet", 15, 0), ("rack", "Rack", 7, 1), ("slot", "Slot", 6, 1),
                          ("channel", "Channel", 8, 1)]),
            ("CARD", [("card_type", "Type", 7, 1), ("system", "System", 9, 1), ("is_circuit", "IS / non-IS", 9, 1)]),
            ("SIGNAL", [("io_tag", "I/O tag", 19, 0), ("service_description", "Service description", 44, 0),
                        ("signal_spec", "Signal specification", 30, 0), ("state", "State", 14, 1)]),
            ("", [("remarks", "Remarks", 26, 0)])]
    e.list_sheet(wb, "Channel List", "I/O CHANNEL LIST", num, doc, head, a["register"])

    ws = wb.create_sheet("Cabinet Sizing")
    for i, w in enumerate([20] * 10, 1):
        ws.column_dimensions[L(i)].width = w
    e.title_block(ws, doc, "CABINET SIZING", num, 10)
    z = a["sizing"]
    keys = ["system", "used", "channels", "cards", "racks", "io_cabinets", "isolators", "terminals", "rail_m",
            "marshalling_cabinets"]
    tot = ["TOTAL"] + [round(sum(x[k] for x in z), 1) for k in keys[1:]]
    end = e.table(ws, 5, ["System", "Signals", "Channels installed", "Cards", "Racks", "I/O cabinets", "Isolators",
                          "Terminals", "DIN rail (m)", "Marshalling cabinets"],
                  [[x[k] for k in keys] for x in z] + [tot], bold_last=True)
    m = hw["marshalling"]
    ch = "; ".join(f"{s}: " + ", ".join(f"{t} {n}" for t, n in c.items()) for s, c in hw["channels"].items())
    for i, t in enumerate((
            f"Hardware: {hw['name']}.", f"Channels per card: {ch}. {ns} I/O slots per rack, "
            f"{hw['racks_per_cabinet']} racks per cabinet, {hw['spare_slot_percent']} % spare slots.",
            f"Marshalling: {m['terminals_per_channel']} terminals of {m['terminal_width_mm']} mm per channel, "
            f"isolator {m['isolator_width_mm']} mm per IS channel, {m['rail_per_cabinet_mm'] / 1000:g} m usable rail "
            f"per cabinet, {m['spare_space_percent']} % spare space.",
            "Channels with an open protection concept (TBD) are counted with an isolator.",
            "To move a signal, move its I/O tag to another row of the Channel List and run again with --assignment.",
            "Not included: controllers, power supplies, network, relays, heat load and temperature rise. The cabinet "
            "itself is verified by its manufacturer (IEC 61439)."), end + 2):
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=10)
        e.put(ws, i, 1, t, e.F(8, color=e.MUTED))
        ws.row_dimensions[i].height = 26 if len(t) > 130 else 14
    e.page(ws, doc, num)
    wb.active = 1
    wb.save(path)
