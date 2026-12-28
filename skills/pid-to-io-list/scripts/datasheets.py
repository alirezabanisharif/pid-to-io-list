"""Fill the Instrument Index from data sheets.

Input: a readings file (format "datasheet-readings/1"), one entry per data
sheet, written while reading the sheets (see DATASHEETS.md). Rules:

  - a blank or TBD index field is filled, and the file and page are logged
  - a value that is already in the index is never overwritten; a different value
    on the data sheet is reported (check C9)
  - range min, max and units are taken together or not at all
  - the SIL on a data sheet is what the device is certified for. It is logged and
    never copied to sil_from_lopa, which comes from the HAZOP/LOPA team
"""
import json
import re

FORMAT = "datasheet-readings/1"
RANGE = ("range_min", "range_max", "range_units")
FIELDS = RANGE + ("alarm_LL", "alarm_L", "alarm_H", "alarm_HH", "instrument_type", "signal_spec",
                  "hazardous_area", "protection_concept", "fail_or_normal_state")
CHECK_ONLY = ("pid_drawing", "line_or_equipment")       # the P&ID owns these: compared, never filled
FAIL = {"fail closed": "FC", "fail close": "FC", "fail open": "FO", "fail last": "FL",
        "fail locked": "FL", "fail in place": "FL", "air to open": "FC", "air to close": "FO"}
UNITS = {"°c": "degc", "deg c": "degc", "c": "degc", "bar(g)": "barg", "bar g": "barg", "kg/hr": "kg/h",
         "m³/h": "m3/h", "m^3/h": "m3/h"}


def number(v):
    """1200, '1 200', '1,200' or '0,5' as a number; None when it is no plain number."""
    s = re.sub(r"\s", "", str(v))
    if re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    elif re.fullmatch(r"[-+]?\d+,\d+", s):
        s = s.replace(",", ".")
    return float(s) if re.fullmatch(r"[-+]?\d+(\.\d+)?", s) else None


def tidy(field, v):
    v = v.strip() if isinstance(v, str) else v
    if field == "fail_or_normal_state":
        return FAIL.get(str(v).lower(), str(v).upper() if len(str(v)) == 2 else v)
    return v


def same(field, a, b):
    x, y = number(a), number(b)
    if x is not None and y is not None:
        return abs(x - y) < 1e-9
    norm = lambda s: re.sub(r"\s+", " ", str(s)).strip().lower()
    a, b = norm(tidy(field, a)), norm(tidy(field, b))
    if field == "range_units":
        a, b = UNITS.get(a, a), UNITS.get(b, b)
    if field == "line_or_equipment":
        a, b = a.replace(" ", ""), b.replace(" ", "")
    return a == b


def load(paths):
    out = []
    for p in paths:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if d.get("format") != FORMAT:
            raise SystemExit(f"{p}: format '{d.get('format')}' not supported; expected {FORMAT}")
        for n, s in enumerate(d.get("datasheets", []), 1):
            where = f"{p}, data sheet {n}"
            if not s.get("tags") or not s.get("source", {}).get("file"):
                raise SystemExit(f"{where}: 'tags' and 'source.file' are required")
            bad = set(s.get("values", {})) - set(FIELDS) - set(CHECK_ONLY)
            if bad & {"sil_from_lopa", "sif_id"}:
                raise SystemExit(f"{where}: {', '.join(sorted(bad))} cannot come from a data sheet. "
                                 "Use 'sil_capability' for the SIL the device is certified for")
            if bad:
                raise SystemExit(f"{where}: unknown field {', '.join(sorted(bad))}")
            out.append(s)
    return out


def apply(index, sheets, drafts, open_item):
    """Fill index rows in place. drafts: {tag: row} as drafted from the P&ID, so a
    generic type such as 'Flow transmitter' may be replaced by the data sheet's.
    Returns (log, findings)."""
    log, finds = [], []
    rows = {}
    for r in index:
        rows.setdefault(r["tag"], []).append(r)
    seen = {}
    for s in sheets:
        src = s["source"]
        ref = f"{src['file']}, p. {src['page']}" if src.get("page") else src["file"]
        vals = {k: tidy(k, v) for k, v in s.get("values", {}).items() if not open_item(v)}
        for tag in s["tags"]:
            add = lambda field, v, action, _t=tag: log.append(
                {"tag": _t, "field": field, "value": v, "action": action, "source": ref})
            say = lambda sev, text, _t=tag: finds.append(("C9", sev, _t, f"{text} [{ref}]"))
            if tag not in rows:
                say("Warning", "data sheet for a tag that is not in the index")
                continue
            if tag in seen and seen[tag] != s.get("datasheet_no"):
                say("Warning", f"a second data sheet ({s.get('datasheet_no')}) for this tag, "
                    f"first one: {seen[tag]}")
            seen.setdefault(tag, s.get("datasheet_no"))
            for r in rows[tag]:
                todo = dict(vals)
                if s.get("datasheet_no"):
                    todo["datasheet_no"] = s["datasheet_no"]
                rng = {k: todo.pop(k) for k in RANGE if k in todo}
                clash = [k for k in rng if not open_item(r[k]) and not same(k, r[k], rng[k])]
                if clash:
                    show = lambda d: " ".join(str(d.get(k, "")) for k in RANGE).strip()
                    say("Warning", f"range is '{show(r)}' in the index and '{show(rng)}' on the data sheet: "
                        "index kept")
                else:
                    todo.update(rng)
                for k, v in todo.items():
                    if k in CHECK_ONLY:
                        if not open_item(r[k]) and not same(k, r[k], v):
                            say("Warning", f"{k} is '{r[k]}' on the P&ID and '{v}' on the data sheet")
                    elif open_item(r[k]) or (k == "instrument_type" and
                                             r[k] == drafts.get(tag, {}).get(k)):
                        r[k] = v
                        add(k, v, "filled")
                    elif not same(k, r[k], v):
                        sev = "Error" if k == "fail_or_normal_state" else "Warning"
                        say(sev, f"{k} is '{r[k]}' in the index and '{v}' on the data sheet: index kept")
            if s.get("sil_capability"):
                add("sil_capability", s["sil_capability"],
                    "logged only: certified capability of the device, not the SIL required by the LOPA")
    return log, finds
