"""Cause and effect matrix from the interlocks drawn on the P&ID.

One relation per row: this cause makes this effect act. The list of relations is
the master record and the matrix is drawn from it. Give the edited workbook back
with --cause-effect: what the P&ID and the index say is refreshed, what the
engineer filled in is kept. See CAUSE_EFFECT.md for the rules and their basis.

SIL is copied from the index (HAZOP/LOPA input). Nothing here computes it.
"""
import csv
import re
from collections import defaultdict

COLS = ["logic", "system", "cause", "cause_description", "sensor", "limit", "set_point", "voting",
        "cause_sif", "cause_sil", "effect", "effect_description", "output_signal", "fail_position",
        "effect_sif", "effect_sil", "action", "time_delay", "reset", "bypass", "pid_drawing", "source", "remarks"]
KEEP = ["action", "time_delay", "reset", "bypass", "remarks"]        # the engineer's once filled in
ACTIONS = {"CL": "Close", "OP": "Open", "ON": "Start", "OFF": "Stop"}
NONE = ("NONE", "-")                                                 # looked at: this cause does nothing here
WORDS = {"HH": "high-high", "H": "high", "L": "low", "LL": "low-low"}
CHECKS = {
    "C15": ("Every interlock has a cause, an effect and the I/O signals for both",
            "ISA-5.1-2009 for the tags; project"),
    "C16": ("Every relation has an action, and a valve trips to its fail position", "Project"),
    "C17": ("Voting and reset are filled in for the SIS; cause and effect name the same SIF",
            "IEC 61511-1:2003 clause 10 (safety requirements specification)"),
    "C18": ("The matrix and the P&ID hold the same relations", "Project")}


LETTERS = {"trip": ["I", "IS"], "other": ["UC", "US", "UY"]}


def set_logic(letters):
    """Function letters of logic bubbles in this project (project file, logic_letters)."""
    LETTERS.update({k: list(v) for k, v in letters.items()})


def is_logic(func):
    """Interlock bubble: I, or a user-defined logic function drawn as such (IS, UY...)."""
    return func in LETTERS["trip"] or func in LETTERS["other"]


def limit_of(func):
    m = re.search(r"[SA](HH|LL|H|L)$", func[1:])
    return m.group(1) if m else ""


def draft(S, index, io):
    """Relations as drawn on the P&ID."""
    from pid_to_io import SOFTWARE, connect, role
    D, _, out, inn, _ = connect(S)
    R = {r["tag"]: r for r in index}
    soft = lambda i: D[i]["loc"] in SOFTWARE
    sys_of = lambda i: "SIS" if D[i]["loc"] == "SIS" else "BPCS"
    kind = lambda i: D[i]["kind"]
    sens = lambda i: role(D[i]["func"], D[i]["kind"], D[i]["loc"]) in ("transmitter", "switch", "element") \
        or D[i]["func"].startswith("H")

    def sensors(i):
        seen, todo, hit = set(), [i], set()
        while todo:
            j = todo.pop()
            if j in seen or (j != i and is_logic(D[j]["func"])):
                continue
            seen.add(j)
            if not soft(j) and sens(j):
                hit.add(j)
            else:
                todo += inn[j]
        return hit

    def effects(i):
        """Final elements reached from i, with the functions in between; stops at other interlocks."""
        seen, todo, hit = {i}, [(j, ()) for j in out[i]], {}
        while todo:
            j, via = todo.pop(0)
            if j in seen:
                continue
            seen.add(j)
            if kind(j) in ("control_valve", "onoff_valve", "motor") or is_logic(D[j]["func"]):
                hit[j] = via
            else:
                todo += [(k, via + (D[j]["tag"],)) for k in out[j]]
        return hit

    rows, F = [], []
    for i in D:
        if not soft(i):
            continue
        if (len(D[i]["func"]) == 1 or re.fullmatch("U[A-Z]", D[i]["func"])) and D[i]["loc"] != "DCS" and inn[i] and out[i] and not is_logic(D[i]["func"]):
            F.append(("C15", "Warning", D[i]["tag"], f"'{D[i]['func']}' looks like a logic bubble: if it is one, "
                      "add the letter to logic_letters in the project file"))
        logic, tag = is_logic(D[i]["func"]), D[i]["tag"]
        hit = effects(i)
        if not logic:                                    # a function that switches a machine or valve itself
            if any(is_logic(D[j]["func"]) for j in inn[i]):
                continue                                 # only passes on a trip: listed under that interlock
            hit = {j: v for j, v in hit.items() if not v and not is_logic(D[j]["func"])
                   and kind(j) in ("motor", "onoff_valve")}
            if not hit:
                if limit_of(D[i]["func"]) and "S" in D[i]["func"][1:] and not any(
                        is_logic(D[j]["func"]) for j in out[i]):
                    F.append(("C15", "Error", tag, "trip function without an interlock or final element on the P&ID"))
                continue
        causes = sorted(inn[i], key=lambda j: D[j]["tag"]) if logic else [i]
        if not causes:
            F.append(("C15", "Error", tag, "interlock without a cause on the P&ID"))
        if not hit:
            F.append(("C15", "Error", tag, "interlock without an effect on the P&ID"))
        for c in causes:
            ss = sorted(D[j]["tag"] for j in sensors(c)) if not (c != i and is_logic(D[c]["func"])) else []
            own = limit_of(D[c]["func"])
            # a trip is an interlock bubble or a switch function; other logic may start as well as stop
            trip = D[i]["func"] in LETTERS["trip"] or bool(own)
            drawn = re.findall(r"\b(HH|H|LL|L)\b", D[c]["alarms"]) if not own and not (
                c != i and is_logic(D[c]["func"])) else []
            trip = trip and len(set(drawn)) < 2          # several limits drawn: which one trips is open
            for lim, (e, via) in ((x, y) for x in ([own] if own else drawn or [""]) for y in hit.items()):
                t = D[e]["tag"]
                fail = str(R.get(t, {}).get("fail_position") or D[e]["fail"] or "")
                act = "TBD"
                if is_logic(D[e]["func"]):
                    act = "TRIP"
                elif trip and kind(e) == "motor":
                    act = "OFF"
                elif trip:
                    act = {"FC": "CL", "FO": "OP"}.get(fail.upper(), "TBD")
                rem = [f"through {', '.join(via)}"] if via else []
                if act == "TBD" and not trip:
                    rem.append("the P&ID shows the link, not what it does")
                rows.append(dict(dict.fromkeys(COLS, ""), logic=tag, system=sys_of(i), cause=D[c]["tag"],
                                 sensor="; ".join(ss), limit=lim, effect=t, fail_position=fail, action=act,
                                 pid_drawing=D[c]["drawing"], source="P&ID", remarks="; ".join(rem)))
    return rows, F


def enrich(rows, index, io):
    """Copy what the index and the I/O List know into the relations."""
    R = {r["tag"]: r for r in index}
    sig = defaultdict(list)
    for s in io:
        sig[s["instrument_tag"]].append(s)
    val = lambda tags, col: "; ".join(dict.fromkeys(
        str(R[t][col]).strip() for t in tags if t in R and str(R[t][col] or "").strip()))
    for r in rows:
        ss = [t.strip() for t in str(r["sensor"]).split(";") if t.strip()]
        lim = str(r["limit"]).strip()
        r["set_point"] = val(ss, "alarm_" + lim) if lim in WORDS else ""
        r["voting"], r["cause_sif"], r["cause_sil"] = (val(ss, c) for c in ("redundancy", "sif_id", "sil_from_lopa"))
        d = val(ss[:1], "service_description")
        head, _, rest = d.partition(",")
        r["cause_description"] = f"{head} {WORDS.get(lim, 'limit not on the P&ID')},{rest}" if d else \
            ("trip of another interlock" if r["cause"] != r["logic"] and not ss else "")
        e = r["effect"]
        r["effect_description"] = val([e], "service_description")
        r["effect_sif"], r["effect_sil"] = val([e], "sif_id"), val([e], "sil_from_lopa")
        if e in R and R[e]["fail_position"]:
            r["fail_position"] = R[e]["fail_position"]
        o = [s for s in sig[e] if s["direction"] == "Output" and s["system"] == r["system"]]
        if not o and (m := re.match(r"through ([^;]+)", str(r["remarks"] or ""))):     # solenoid with its own tag
            o = [s for t in m.group(1).split(",") for s in sig[t.strip()] if s["direction"] == "Output"]
        trip = [s for s in o if s["io_tag"].endswith("-TRIP")]
        want = {"ON": "-START", "OFF": "-STOP", "CL": "-CLOSE", "OP": "-OPEN"}.get(str(r["action"]).upper(), "?")
        o = trip or [s for s in o if s["io_tag"].endswith(want)] or o
        r["output_signal"] = "; ".join(s["io_tag"] for s in o)
        r["_in"] = bool(ss) and all(any(s["direction"] == "Input" and s["system"] == r["system"] for s in sig[t])
                                    for t in ss)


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
            if any("logic" in r and "effect" in r for r in raw[:12]):
                break
    top = next((i for i, r in enumerate(raw[:12]) if "logic" in r and "effect" in r), None)
    if top is None:
        raise SystemExit(f"{path}: not a cause and effect list (no row with the field names)")
    head, rows = [str(h).strip() for h in raw[top]], []
    for r in raw[top + 1:]:
        d = dict(dict.fromkeys(COLS, ""), **{h: str(v).strip() for h, v in zip(head, r) if h in COLS})
        if d["logic"] and d["cause"] and d["effect"] and d["logic"] != "Interlock":
            rows.append(d)
    return rows


def label(r):
    """Cause as printed: the limit is added when the tag does not say it."""
    return r["cause"] if not r["limit"] or limit_of(r["cause"].split("-")[0]) else f"{r['cause']} {r['limit']}"


def build(S, index, io, old_path=None, drawn=True):
    """Relations and findings. drawn: a P&ID was given in this run."""
    rows, F = draft(S, index, io) if drawn else ([], [])
    say = lambda c, sev, item, text: F.append((c, sev, item, text))
    key = lambda r: (r["logic"], r["cause"], r["limit"], r["effect"])
    name = lambda r: f"{r['logic']}: {label(r)} -> {r['effect']}"
    if old_path:
        now = {key(r): r for r in rows}
        for o in read(old_path):
            r = now.pop(key(o), None)
            if r is None:
                rows.append(o)
                if not drawn:
                    continue
                if o["source"] == "P&ID":
                    say("C18", "Error", name(o), "no longer drawn on the P&ID: delete the row or correct the P&ID")
                else:
                    o["source"] = "Engineer"
                    say("C18", "Warning", name(o), "added by hand, not drawn on the P&ID")
                continue
            for k in KEEP:
                if o[k] and o[k] != r[k] and o[k].upper() != "TBD":
                    if k == "action" and r[k] != "TBD":
                        say("C16", "Info", name(r), f"action {o[k]} kept, the draft from the P&ID is {r[k]}")
                    r[k] = o[k]
        for r in now.values():
            say("C18", "Info", name(r), "new on the P&ID")
    enrich(rows, index, io)
    logics = {r["logic"] for r in rows}
    for r in rows:
        r["action"] = a = str(r["action"]).upper()
        n, fail = name(r), str(r["fail_position"]).upper()
        if a in ("", "TBD"):
            say("C16", "Error" if r["system"] == "SIS" else "Warning", n, "action open: fill in CL, OP, ON, OFF or NONE")
        elif a not in ACTIONS and a not in NONE and a != "TRIP":
            say("C16", "Error", n, f"unknown action '{r['action']}': use CL, OP, ON, OFF or NONE")
        elif (a, fail) in (("CL", "FO"), ("OP", "FC")):
            say("C16", "Warning", n, f"{ACTIONS[a].lower()}s a valve that fails the other way ({fail}): "
                "the trip then needs power or air")
        if r["effect"] not in logics and not r["output_signal"]:
            say("C15", "Error", n, f"{r['effect']} has no output signal in the {r['system']}: check io_signals")
        if r["cause"] not in logics or r["cause"] == r["logic"]:
            if not r["sensor"] and not re.match(r"(\d+-)?H", r["cause"]):     # a hand switch is its own cause
                say("C15", "Error", n, "no measurement found behind this cause")
            elif not r["limit"]:
                say("C15", "Warning", n, "the P&ID does not say at which limit: "
                    "add the letters (H, LL...) or a switch bubble there")
            if r["sensor"] and not r["_in"]:
                say("C15", "Error", n, f"{r['sensor']} has no input signal in the {r['system']}")
        ids = lambda s: {x.strip() for x in re.split(r"[;,]", str(s)) if x.strip() and x.strip().upper() != "TBD"}
        a, b = ids(r["cause_sif"]), ids(r["effect_sif"])
        if r["system"] == "SIS" and a and b and not a & b:
            say("C17", "Warning", n, f"cause belongs to {', '.join(sorted(a))}, effect to {', '.join(sorted(b))}")
    for g in sorted(logics):
        rs = [r for r in rows if r["logic"] == g]
        if rs[0]["system"] != "SIS":
            continue
        miss = [w for w, k in (("voting (redundancy in the index)", "voting"), ("reset", "reset"))
                if any(str(r[k]).strip().upper() in ("", "TBD") for r in rs if k != "voting" or r["sensor"])]
        if miss:
            say("C17", "Warning", g, "open: " + ", ".join(miss))
    rows.sort(key=lambda r: (r["system"] != "SIS", r["logic"], r["cause"], -"LL L H HH".find(r["limit"] or "LL"), r["effect"]))
    for r in rows:
        r.pop("_in", None)
    texts = S.texts                                      # all of them: they say what the lines do not
    return {"relations": rows, "texts": texts}, list(dict.fromkeys(F))


HEAD = [("LOGIC", [("logic", "Interlock", 11, 1), ("system", "System", 8, 1)]),
        ("CAUSE", [("cause", "Cause", 12, 0), ("cause_description", "Description", 36, 0), ("sensor", "Sensor", 12, 0),
                   ("limit", "Limit", 6, 1), ("set_point", "Set point", 10, 1), ("voting", "Voting", 8, 1),
                   ("cause_sif", "SIF", 9, 1), ("cause_sil", "SIL (LOPA)", 8, 1)]),
        ("EFFECT", [("effect", "Effect", 12, 0), ("effect_description", "Description", 36, 0),
                    ("output_signal", "Output signal", 15, 0), ("fail_position", "Fail pos.", 7, 1),
                    ("effect_sif", "SIF", 9, 1), ("effect_sil", "SIL (LOPA)", 8, 1)]),
        ("RELATION", [("action", "Action", 8, 1), ("time_delay", "Time delay", 9, 1), ("reset", "Reset", 10, 1),
                      ("bypass", "Bypass", 10, 1)]),
        ("", [("pid_drawing", "P&ID", 22, 0), ("source", "Source", 9, 1), ("remarks", "Remarks", 32, 0)])]


def write_xlsx(res, path, drawings):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter as L
    import epc_workbook as e
    ce, doc = res["cause_effect"], res["cfg"]["document"]
    num, rel = doc["cause_effect_number"], ce["relations"]
    wb = Workbook()
    wb.remove(wb.active)
    e.cover_sheet(wb, doc, "CAUSE AND EFFECT", num, doc["index_number"], drawings)

    causes = list(dict.fromkeys((r["logic"], r["cause"], r["limit"]) for r in rel))
    effs = list(dict.fromkeys(r["effect"] for r in rel))
    C = {(r["logic"], r["cause"], r["limit"]): dict(r, cause=label(r)) for r in rel}
    E = {t: {k: "; ".join(dict.fromkeys(p for x in rel if x["effect"] == t        # SIS rows come first
                                        for p in str(x[k]).split("; ") if p))
             for k in ("effect", "effect_description", "output_signal", "fail_position", "effect_sif", "effect_sil")}
         for t in effs}
    cell = {(r["logic"], r["cause"], r["limit"], r["effect"]): r for r in rel}
    left = [("Interlock", "logic", 11), ("Cause", "cause", 13), ("Description", "cause_description", 40),
            ("Sensor", "sensor", 13), ("Set point", "set_point", 10), ("Voting", "voting", 8),
            ("SIF", "cause_sif", 9), ("SIL (LOPA)", "cause_sil", 9)]
    n0, ncol = len(left), len(left) + max(len(effs), 4)
    ws = wb.create_sheet("Matrix")
    for i, (_, _, w) in enumerate(left, 1):
        ws.column_dimensions[L(i)].width = w
    for i in range(n0 + 1, ncol + 1):
        ws.column_dimensions[L(i)].width = 9 if len(effs) > 4 else 12
    e.title_block(ws, doc, "CAUSE AND EFFECT MATRIX", num, ncol)
    up = Alignment(text_rotation=90, horizontal="center", vertical="center", wrap_text=True)
    lines = [("EFFECT", "effect", 78, True), ("DESCRIPTION", "effect_description", 150, False),
             ("OUTPUT SIGNAL", "output_signal", 92, False), ("FAIL POSITION", "fail_position", 34, False),
             ("SIF", "effect_sif", 44, False), ("SIL (LOPA)", "effect_sil", 34, False)]
    opened = lambda v: str(v or "").strip().upper() in ("", "TBD")
    for k, (lab, key, h, bold) in enumerate(lines):
        r = 5 + k
        ws.row_dimensions[r].height = h
        if k:
            e.span(ws, r, 7, r, n0, lab, e.F(8, True, e.MUTED), e.mid("center"), None)
        else:
            e.span(ws, r, 7, r, n0, lab, e.F(8, True, e.MUTED), e.mid("center"), None)
            e.span(ws, r, 1, r + len(lines) - 1, 6, "Action:  CL close   OP open   ON start   OFF stop   TRIP trips another interlock   TBD open point\n\n"
                   "Every cause acts alone (OR). Voting between sensors is in the Voting column.\n\n"
                   "CL, OP and OFF of a trip are drafted from the fail position and the motor. Red ?: SIL to be taken "
                   "from the HAZOP/LOPA report.\n\nEdit the Relations sheet, not this one.",
                   e.F(8, color=e.MUTED), Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1), None)
        for i, t in enumerate(effs, n0 + 1):
            v = E[t][key]
            miss = key == "effect_sil" and opened(v) and any(x["effect"] == t and x["system"] == "SIS" for x in rel)
            e.put(ws, r, i, v or ("?" if miss else ""), e.F(9 if bold else 8, bold), up, "F4B0B0" if miss else None, e.BOX)
    r = 5 + len(lines)
    for i, (lab, _, _) in enumerate(left, 1):
        e.put(ws, r, i, lab, e.F(8, True, "FFFFFF"), e.mid("center"), e.NAVY, e.BOX)
    for i in range(n0 + 1, n0 + len(effs) + 1):
        e.put(ws, r, i, i - n0, e.F(8, True, "FFFFFF"), e.mid("center"), e.NAVY, e.BOX)
    ws.row_dimensions[r].height = 20
    tint = {"CL": "F9D9C0", "OFF": "F9D9C0", "OP": "D9EAD3", "ON": "D9EAD3", "TRIP": "CFE2F3"}
    last = None
    for g in causes:
        c = C[g]
        if c["system"] != last:
            r, last = r + 1, c["system"]
            e.span(ws, r, 1, r, n0 + len(effs), last, e.F(9, True, e.NAVY), e.mid(), e.PLAIN)
        r += 1
        ws.row_dimensions[r].height = 24
        for i, (_, key, _) in enumerate(left, 1):
            v = c[key]
            miss = key == "cause_sil" and c["system"] == "SIS" and opened(v)
            bg = "F4B0B0" if miss else "F8CBAD" if str(v).upper() == "TBD" else None
            e.put(ws, r, i, v or ("?" if miss else ""), e.F(8, key == "cause"),
                  e.mid("left" if key == "cause_description" else "center"), bg, e.BOX)
        for i, t in enumerate(effs, n0 + 1):
            x = cell.get(g + (t,))
            v = x["action"] if x and x["action"] not in NONE else ""
            e.put(ws, r, i, v, e.F(9, True), e.mid("center"),
                  ("F8CBAD" if opened(v) else tint.get(v)) if x and x["action"] not in NONE else None, e.BOX)
    ws.freeze_panes, ws.print_title_rows = f"{L(n0 + 1)}{6 + len(lines)}", f"1:{5 + len(lines)}"
    if ce["texts"]:
        r += 2
        e.span(ws, r, 1, r, n0, "NOTES ON THE P&ID", e.F(8, True, "FFFFFF"), e.mid(), e.NAVY)
        for d, t in ce["texts"]:
            r += 1
            e.span(ws, r, 1, r, 2, d, e.F(8), e.mid(wrap=False))
            e.span(ws, r, 3, r, n0, t, e.F(8), e.mid())
            ws.row_dimensions[r].height = 24
    e.page(ws, doc, num)

    owner = dict({k: e.PID for k in COLS}, **dict(dict.fromkeys(KEEP, e.INPUT), action=e.DRAFT))
    e.list_sheet(wb, "Relations", "CAUSE AND EFFECT RELATIONS", num, doc, HEAD, rel, owner)
    mine = [f for f in res["findings"] if f["check"] in ("C15", "C16", "C17", "C18") or
            f["check"] == "C5" and f["item"] in {t for x in rel for t in [x["effect"]] + x["sensor"].split("; ")}]
    e.open_items(wb, doc, num, mine, [], res["checks"])
    wb.active = 1
    wb.save(path)
