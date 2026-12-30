"""Excel files laid out as engineering documents: cover with revision table,
title block on every sheet, grouped headers, open items, legend, A3 print setup.

Every list keeps a hidden row with the field names above the printed header, so
pid_to_io.py can read an edited file back. Do not delete that row.
"""
import os

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.datavalidation import DataValidation

NAVY, GRID, MUTED = "1F3A5F", "9AA5B1", "6B7280"
PID, DRAFT, INPUT, PLAIN = "D9E2EC", "E3ECD6", "FFF2CC", "EEF1F4"
F = lambda size=8, bold=False, color="000000", italic=False: Font(
    name="Arial", size=size, bold=bold, color=color, italic=italic)
fill = lambda c: PatternFill("solid", fgColor=c)
thin, med = Side(style="thin", color=GRID), Side(style="medium", color=NAVY)
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
mid = lambda h="left", wrap=True: Alignment(horizontal=h, vertical="center", wrap_text=wrap,
                                           indent=1 if h == "left" else 0)

# field: (printed header, column width, centred)
INDEX_HEAD = [
    ("IDENTIFICATION", [("tag", "Tag no.", 14, 0), ("loop_number", "Loop no.", 7.5, 1),
                        ("measured_variable", "Meas. var.", 6, 1), ("function", "Function", 8, 1)]),
    ("SERVICE", [("service_description", "Service description", 38, 0),
                 ("instrument_type", "Instrument type", 20, 0)]),
    ("P&ID AND LOCATION", [("pid_drawing", "P&ID no.", 21, 0),
                           ("line_or_equipment", "Line / equipment", 21, 0), ("location", "Location", 8, 1)]),
    ("DOCUMENTS", [("datasheet_no", "Data sheet no.", 11, 0),
                   ("installation_detail_no", "Install. detail no.", 11, 0),
                   ("location_plan_no", "Location plan no.", 11, 0)]),
    ("CALIBRATED RANGE", [("range_min", "Min", 6.5, 1), ("range_max", "Max", 6.5, 1),
                          ("range_units", "Units", 6.5, 1)]),
    ("ALARM / TRIP SET POINTS", [("alarm_LL", "LL", 6, 1), ("alarm_L", "L", 6, 1), ("alarm_H", "H", 6, 1),
                                 ("alarm_HH", "HH", 6, 1)]),
    ("SYSTEM AND SAFETY", [("system", "System", 8, 1), ("sif_id", "SIF no.", 9, 1),
                           ("sil_from_lopa", "SIL (from LOPA)", 8, 1)]),
    ("HAZARDOUS AREA", [("hazardous_area", "Area class.", 12, 1), ("protection_concept", "Ex protection", 9, 1)]),
    ("P&ID ISSUE", [("status", "Status", 7, 1), ("revision", "Rev.", 5, 1)]),
    ("I/O", [("io_signals", "I/O signals", 24, 0), ("signal_spec", "Signal spec.", 15, 0),
             ("fail_position", "Fail position", 8, 1), ("contact", "Contact NO / NC", 10, 1),
             ("redundancy", "Voting", 7, 1)]),
    ("ALARM RATIONALIZATION", [("alarm_priority", "Priority", 9, 1), ("alarm_class", "Class", 13, 1)]),
    ("SIS / BPCS SHARING", [("also_used_by", "Also used by", 8, 1),
                            ("sharing_justification", "Justification", 16, 0)]),
    ("ADDED FOR THE I/O LIST", [("set_point", "Set point", 8, 1), ("power_supply", "Power supply", 14, 0),
                                ("segment", "Bus segment", 10, 1),
                                ("interlock", "Interlock", 12, 0)]),
    ("", [("remarks", "Remarks", 28, 0)])]
IO_HEAD = [
    ("SIGNAL", [("no", "No.", 5, 1), ("io_tag", "I/O tag", 18, 0), ("instrument_tag", "Instrument tag", 15, 0),
                ("loop_number", "Loop no.", 8, 1), ("service_description", "Service", 36, 0), ("signal_description", "Signal", 18, 0),
                ("instrument_type", "Instrument type", 26, 0), ("line_or_equipment", "Line / equipment", 17, 0),
                ("pid_drawing", "P&ID no.", 21, 0), ("from", "From", 9, 1), ("to", "To", 9, 1),
                ("signal_type", "Type", 6, 1),
                ("signal_spec", "Signal specification", 31, 0), ("power_supply", "Power", 19, 0), ("direction", "Direction", 9, 1)]),
    ("SYSTEM", [("system", "System", 9, 1), ("is_circuit", "IS / non-IS", 9, 1),
                ("fail_position", "Fail position", 8, 1), ("contact", "NO / NC", 7, 1), ("redundancy", "Voting", 8, 1)]),
    ("RANGE", [("range_min", "Min", 7, 2), ("range_max", "Max", 7, 2), ("range_units", "Unit", 7, 1)]),
    ("ALARM AND TRIP", [("alarm_LL", "LL", 6, 1), ("alarm_L", "L", 6, 1), ("set_point", "SP", 6, 1),
               ("alarm_H", "H", 6, 1), ("alarm_HH", "HH", 6, 1),
               ("alarm_priority", "Priority", 9, 1), ("alarm_class", "Class", 10, 1), ("interlock", "Interlock", 12, 0)]),
    ("I/O ASSIGNMENT", [("segment", "Segment", 10, 1), ("cabinet", "Cabinet", 14, 1), ("rack", "Rack", 6, 1),
                                      ("slot", "Slot", 6, 1), ("channel", "Channel", 8, 1),
                                      ("cable_no", "Cable no.", 12, 0)]),
    ("", [("remarks", "Remarks", 30, 0)])]
HIDE = ("direction",)                                   # says the same as From and To
COVER = [("client", "CLIENT"), ("project", "PROJECT"), ("project_no", "PROJECT NO."), ("unit", "UNIT")]
ABBREVIATIONS = [
    ("AI / AO", "Analogue input / output"), ("RTD / TC", "Resistance thermometer / thermocouple wired direct"),
    ("PULSE", "Pulse input: card with a counter"), ("NO / NC", "Contact at rest: no pressure, level, flow or heat; valve not at the switch"),
    ("SL", "Serial, fieldbus or network signal: no channel"), ("SP", "Set point of the controller"), ("DI / DO", "Digital input / output"),
    ("BPCS", "Basic process control system (DCS or PLC)"), ("SIS", "Safety instrumented system"),
    ("SIF / SIL", "Safety instrumented function / safety integrity level"),
    ("LOPA", "Layer of protection analysis"), ("MCC", "Motor control centre"),
    ("IS", "Intrinsically safe circuit (Ex i)"), ("FC / FO / FL", "Fail closed / open / last position"),
    ("LL, L, H, HH", "Low-low, low, high, high-high"), ("ZSO / ZSC", "Valve open / closed limit switch"),
    ("RUN / FLT / REM", "Motor running / fault / remote selected"), ("TRIP", "Trip output from the SIS"),
    ("TBD", "To be determined: open item"), ("none", "Device without I/O to a control system")]


def empty(v):
    return v is None or str(v).strip() == ""


def put(ws, r, c, v, font=None, align=None, bg=None, border=None):
    cell = ws.cell(r, c)
    if not empty(v):
        cell.value = v
        if isinstance(v, str):                          # text stays text: loop 0110, "=..."
            cell.data_type, cell.number_format = "s", "@"
    cell.font = font or F()
    cell.alignment = align or mid()
    if bg:
        cell.fill = fill(bg)
    if border:
        cell.border = border
    return cell


def span(ws, r1, c1, r2, c2, v, font=None, align=None, bg=None, border=BOX):
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            put(ws, r, c, None, bg=bg, border=border)
    put(ws, r1, c1, v, font, align, bg, border)
    if (r1, c1) != (r2, c2):
        ws.merge_cells(start_row=r1, start_column=c1, end_row=r2, end_column=c2)


def last_rev(doc):
    r = doc["revisions"][-1] if doc["revisions"] else {}
    return str(r.get("rev", "")), str(r.get("date", ""))


def page(ws, doc, number, portrait=False, paper=8):
    p = ws.page_setup
    p.orientation, p.paperSize = "portrait" if portrait else "landscape", paper
    p.fitToWidth, p.fitToHeight = 1, 1 if portrait else 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    m = ws.page_margins
    m.left = m.right = 0.4
    m.top, m.bottom, m.footer = 0.4, 0.55, 0.25
    amp = lambda s: str(s).replace("&", "&&")
    ws.oddFooter.left.text = amp(f"{number}  Rev. {last_rev(doc)[0]}".strip() if number else "")
    ws.oddFooter.right.text = "Page &P of &N"
    ws.oddFooter.left.size = ws.oddFooter.right.size = 8
    ws.sheet_view.showGridLines = False


def title_block(ws, doc, title, number, ncol):
    """Rows 1 to 3 over the full width of the list."""
    w = [ws.column_dimensions[L(c)].width for c in range(1, ncol + 1)]
    total, cum, cut = sum(w), 0, []
    for c, x in enumerate(w, 1):
        cum += x
        for k, f in enumerate((0.26, 0.72)):
            if len(cut) == k and cum >= f * total:
                cut.append(c)
    a, b = max(1, cut[0]), min(cut[1], ncol - 2)
    lab = b + 1 + max(1, (ncol - b) // 2)
    rev, date = last_rev(doc)
    left = [doc["company"], f"CLIENT: {doc['client']}" if doc["client"] else "",
            "PROJECT: " + " ".join(x for x in (doc["project_no"], doc["project"]) if x)
            if doc["project"] or doc["project_no"] else ""]
    for i, t in enumerate(left, 1):
        span(ws, i, 1, i, a, t, F(10 if i == 1 else 8, i == 1, NAVY if i == 1 else "000000"),
             mid(wrap=False))
    span(ws, 1, a + 1, 2, b, title, F(16, True, NAVY), mid("center"))
    span(ws, 3, a + 1, 3, b, f"UNIT: {doc['unit']}" if doc["unit"] else "", F(8), mid("center"))
    for i, (k, v) in enumerate((("DOCUMENT NO.", number), ("REVISION", rev), ("DATE", date)), 1):
        span(ws, i, b + 1, i, lab - 1, k, F(7, True, MUTED), mid(wrap=False))
        span(ws, i, lab, i, ncol, v, F(9, True), mid(wrap=False))
        ws.row_dimensions[i].height = 17


def list_sheet(wb, name, title, number, doc, head, rows, owner=None):
    ws = wb.create_sheet(name)
    cols = [f for _, fs in head for f in fs]
    n, r0 = len(cols), 7
    for c, (_, _, w, _) in enumerate(cols, 1):
        ws.column_dimensions[L(c)].width = w
    title_block(ws, doc, title, number, n)
    c = 1
    for g, fs in head:
        span(ws, 4, c, 4, c + len(fs) - 1, g, F(8, True, "FFFFFF"), mid("center"), NAVY)
        c += len(fs)
    for c, (key, label, _, _) in enumerate(cols, 1):
        put(ws, 5, c, key)
        put(ws, 6, c, label, F(8, True), mid("center"), owner.get(key, INPUT) if owner else PLAIN, BOX)
    ws.row_dimensions[4].height, ws.row_dimensions[6].height = 24, 34
    ws.row_dimensions[5].hidden = True
    for i, r in enumerate(rows, r0):
        soft = r.get("location") in ("DCS", "PLC", "SIS", "Computer")
        lines = 1
        for c, (key, _, w, centre) in enumerate(cols, 1):
            v = r.get(key, "")
            put(ws, i, c, v, F(8, key in ("tag", "io_tag"), MUTED if soft else "000000", soft and c > 1),
                mid("center" if centre else "left"), None, BOX)
            lines = max(lines, -(-len(str(v)) // max(1, int(w * 1.25))))
        ws.row_dimensions[i].height = max(14, 11 * lines + 3)
    end = r0 + max(len(rows), 1) - 1
    area = f"A{r0}:{L(n)}{end}"
    ws.conditional_formatting.add(area, CellIsRule(operator="equal", formula=['"TBD"'], fill=fill("F8CBAD")))
    keys = [k[0] for k in cols]
    if "sil_from_lopa" in keys:
        s, q, t, loc = (L(keys.index(k) + 1) for k in ("system", "sil_from_lopa", "io_signals", "location"))
        ws.conditional_formatting.add(f"{q}{r0}:{q}{end}", FormulaRule(formula=[
            f'AND({q}{r0}="",{loc}{r0}<>"SIS",OR({s}{r0}="SIS",ISNUMBER(SEARCH("@SIS",{t}{r0}))))'],
            fill=fill("F4B0B0")))
        dv = DataValidation(type="list", formula1='"BPCS,SIS,F&G,Package"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(f"{s}{r0}:{s}{end + 200}")
    first = 2 if keys[0] == "no" else 1
    for c, k in enumerate(keys, 1):                     # kept in the file, not printed
        if k in HIDE or (not owner and k in ("segment", "cabinet", "rack", "slot", "channel", "cable_no") and all(empty(r.get(k)) for r in rows)):
            ws.column_dimensions[L(c)].hidden = True
    ws.freeze_panes = f"{L(first + 1)}{r0}"
    ws.auto_filter.ref = f"A6:{L(n)}{end}"
    ws.print_title_rows = "1:6"
    page(ws, doc, number)
    return ws


def cover_sheet(wb, doc, title, number, related, drawings):
    ws = wb.create_sheet("Cover")
    for c, w in enumerate((9, 14, 36, 13, 13, 13), 1):
        ws.column_dimensions[L(c)].width = w
    span(ws, 1, 1, 4, 6, "", border=Border(left=med, right=med, top=med, bottom=med))
    logo = doc["logo"]
    if logo and os.path.exists(logo):
        from openpyxl.drawing.image import Image
        im = Image(logo)
        k = min(150 / im.width, 78 / im.height)
        im.width, im.height = im.width * k, im.height * k
        from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
        from openpyxl.drawing.xdr import XDRPositiveSize2D
        px = 9525
        im.anchor = OneCellAnchor(_from=AnchorMarker(col=0, colOff=8 * px, row=0, rowOff=8 * px),
                                  ext=XDRPositiveSize2D(int(im.width * px), int(im.height * px)))
        ws.add_image(im)
    for r in range(1, 5):
        ws.row_dimensions[r].height = 18
    ws["A1"].value, ws["A1"].font, ws["A1"].alignment = doc["company"] or None, F(16, True, NAVY), mid("center")
    r = 6
    for key, label in COVER:
        span(ws, r, 1, r, 2, label, F(9, True, MUTED))
        span(ws, r, 3, r, 6, doc[key], F(10), bg=None if doc[key] else INPUT)
        ws.row_dimensions[r].height = 20
        r += 1
    span(ws, 12, 1, 15, 6, title, F(26, True, NAVY), mid("center"))
    for r, label, v in ((17, "DOCUMENT NO.", number), (18, "RELATED DOCUMENT", related)):
        span(ws, r, 1, r, 2, label, F(9, True, MUTED))
        span(ws, r, 3, r, 6, v, F(11, r == 17), bg=None if v else INPUT)
        ws.row_dimensions[r].height = 20
    span(ws, 20, 1, 20, 6, "REFERENCE P&IDs", F(8, True, "FFFFFF"), mid("center"), NAVY)
    r = 21
    for num, rev, st in drawings or [("", "", "")]:
        span(ws, r, 1, r, 3, num, F(9))
        span(ws, r, 4, r, 4, f"Rev. {rev}" if rev else "", F(9), mid("center"))
        span(ws, r, 5, r, 6, st, F(9), mid("center"))
        r += 1
    r += 1
    span(ws, r, 1, r + 1, 6, "PRELIMINARY: for review by the responsible instrument and control engineer. "
         "SIL, set points and area classification are inputs from their own studies.",
         F(8, False, "9C2A2A"), mid("center"))
    r += 3
    for c, h in enumerate(("REV", "DATE", "DESCRIPTION", "PREPARED", "CHECKED", "APPROVED"), 1):
        put(ws, r, c, h, F(8, True, "FFFFFF"), mid("center"), NAVY, BOX)
    for x in doc["revisions"] + [{}] * max(1, 4 - len(doc["revisions"])):
        r += 1
        for c, k in enumerate(("rev", "date", "description", "prepared", "checked", "approved"), 1):
            put(ws, r, c, x.get(k, ""), F(9), mid("left" if c == 3 else "center"), None, BOX)
        ws.row_dimensions[r].height = 17
    ws.print_area = f"A1:F{r}"
    page(ws, doc, number, portrait=True, paper=9)


def read_cover(path):
    """Document data typed on the cover of an edited index."""
    wb = load_workbook(path, data_only=True)
    if "Cover" not in wb.sheetnames:
        return {}
    ws = wb["Cover"]
    txt = lambda c: "" if c.value is None else str(getattr(c.value, "date", lambda: c.value)()).strip()
    labels = dict({v: k for k, v in COVER}, **{"DOCUMENT NO.": "index_number",
                                               "RELATED DOCUMENT": "io_list_number"})
    out, revs, table = {"company": txt(ws["A1"])}, [], False
    for row in ws.iter_rows(min_row=5, max_col=6):
        v = [txt(c) for c in row]
        if v[0] in labels and not table:
            out[labels[v[0]]] = v[2]
        elif v[0] == "REV":
            table = True
        elif table and any(v):
            revs.append(dict(zip(("rev", "date", "description", "prepared", "checked", "approved"), v)))
    out["revisions"] = revs
    return {k: v for k, v in out.items() if v}


def table(ws, r, head, rows, bold_last=False):
    for c, h in enumerate(head, 1):
        put(ws, r, c, h, F(8, True, "FFFFFF"), mid("center"), NAVY, BOX)
    ws.row_dimensions[r].height = 26
    for k, row in enumerate(rows):
        r += 1
        last, lines = bold_last and k == len(rows) - 1, 1
        for c, v in enumerate(row, 1):
            num = isinstance(v, (int, float))
            put(ws, r, c, v, F(8, last), mid("center" if num else "left"), PLAIN if last else None, BOX)
            lines = max(lines, -(-len(str(v)) // max(1, int(ws.column_dimensions[L(c)].width * 1.15))))
        ws.row_dimensions[r].height = max(15, 11 * lines + 4)
    return r


def open_items(wb, doc, number, findings, notes, checks):
    ws = wb.create_sheet("Open Items")
    for c, w in enumerate((6, 10, 8, 18, 80, 48, 16, 24), 1):
        ws.column_dimensions[L(c)].width = w
    title_block(ws, doc, "OPEN ITEMS", number, 8)
    names = {k: lab for _, fs in INDEX_HEAD for k, lab, _, _ in fs if "_" in k}

    def plain(text):                                    # field names as printed in the header
        for k in sorted(names, key=len, reverse=True):
            text = text.replace(k, names[k])
        return text

    rows = [(f["severity"], f["check"], f["item"], plain(f["finding"]), checks.get(f["check"], ("", ""))[1])
            for f in findings if f["severity"] != "Info"]
    rows += [(s, "P&ID", t, plain(x), "") for s, t, x in notes if s != "Info"]
    end = table(ws, 5, ("No.", "Severity", "Check", "Item", "Finding", "Basis", "Action by", "Closed"),
                [(i,) + r + ("", "") for i, r in enumerate(rows, 1)])
    ws.conditional_formatting.add(f"B6:B{max(end, 6)}", CellIsRule(
        operator="equal", formula=['"Error"'], fill=fill("F4B0B0")))
    ws.freeze_panes, ws.auto_filter.ref, ws.print_title_rows = "A6", f"A5:H{end}", "1:5"
    page(ws, doc, number)


def sheet_log(wb, doc, number, log):
    ws = wb.create_sheet("Data Sheet Log")
    for c, w in enumerate((16, 22, 42, 46, 34, 26), 1):
        ws.column_dimensions[L(c)].width = w
    title_block(ws, doc, "DATA SHEET LOG", number, 6)
    names = {k: lab for _, fs in INDEX_HEAD for k, lab, _, _ in fs}
    names.update(range_min="Range min", range_max="Range max", range_units="Range units",
                 sil_capability="SIL capability", alarm_LL="Set point LL", alarm_L="Set point L",
                 alarm_H="Set point H", alarm_HH="Set point HH")
    end = table(ws, 5, ("Tag no.", "Field", "Value", "Action", "Source", "Checked by"),
                [(x["tag"], names.get(x["field"], x["field"]), str(x["value"]), x["action"], x["source"], "")
                 for x in log])
    ws.freeze_panes, ws.auto_filter.ref, ws.print_title_rows = "A6", f"A5:F{end}", "1:5"
    page(ws, doc, number)


def legend(wb, doc, number, checks):
    ws = wb.create_sheet("Legend")
    for c, w in enumerate((20, 20, 42, 42, 16, 18), 1):
        ws.column_dimensions[L(c)].width = w
    title_block(ws, doc, "LEGEND AND NOTES", number, 6)
    r = 5

    def line(a, b, c=None, bg=None, head=False, h=16):
        nonlocal r
        f = F(8, True, "FFFFFF") if head else F()
        back = NAVY if head else None
        put(ws, r, 1, a, f if head else F(8, True), None, back or bg, BOX)
        span(ws, r, 2, r, 3 if c is not None else 6, b, f, None, back)
        if c is not None:
            span(ws, r, 4, r, 6, c, f, None, back)
        ws.row_dimensions[r].height = h
        r += 1

    line("Colour", "Meaning", head=True)
    for bg, a, b in ((PID, "Blue header", "Follows the P&ID and is refreshed on every run. Change the P&ID, not this cell."),
                     (DRAFT, "Green header", "Drafted by the tool. Change it where needed: your value is kept."),
                     (INPUT, "Yellow header", "Filled in by the engineer."),
                     ("F8CBAD", "Orange cell", "TBD: the item exists on the P&ID, the value is still open."),
                     ("F4B0B0", "Red cell", "SIL missing on an SIS device: enter the value from the HAZOP/LOPA report."),
                     (None, "Grey italic row", "DCS, PLC or SIS function: indexed, but without field wiring.")):
        line(a, b, bg=bg)
    line("I/O signals", "Written as suffix : type @ system, e.g. DO; ZSO:DI; ZSC:DI; TRIP:DO@SIS")
    r += 1
    line("Abbreviation", "Meaning", head=True)
    for a, b in ABBREVIATIONS:
        line(a, b)
    r += 1
    line("Check", "What is checked", "Basis", head=True)
    for k, (a, b) in checks.items():
        line(k, a, b)
    page(ws, doc, number)


def summary_sheet(wb, doc, number, summary, pct):
    ws = wb.create_sheet("IO Summary")
    for c, w in enumerate([12, 12] + [8] * 27, 1):
        ws.column_dimensions[L(c)].width = w
        types = ("AI", "AO", "DI", "DO") + tuple(t for t in ("RTD", "TC", "PULSE", "SL") if any(s["signal_type"] == t for s in summary))
    n = 2 + 3 * (len(types) + 1)
    title_block(ws, doc, "I/O SUMMARY", number, n)
    span(ws, 5, 1, 6, 1, "System", F(8, True, "FFFFFF"), mid("center"), NAVY)
    span(ws, 5, 2, 6, 2, "IS / non-IS", F(8, True, "FFFFFF"), mid("center"), NAVY)
    for k, t in enumerate(types + ("ALL SIGNALS",)):
        span(ws, 5, 3 + 3 * k, 5, 5 + 3 * k, t, F(9, True, "FFFFFF"), mid("center"), NAVY)
        for j, h in enumerate(("Used", "Spare", "Total")):
            put(ws, 6, 3 + 3 * k + j, h, F(8, True), mid("center"), PLAIN, BOX)
    data = {(s["system"], s["is_circuit"], s["signal_type"]): (s["used"], s["spare"], s["total"]) for s in summary}
    lines = sorted({k[:2] for k in data})
    tot, r = [0] * (n - 2), 7
    for ln in lines:
        v = [x for t in types for x in data.get(ln + (t,), (0, 0, 0))]
        v += [sum(v[j::3]) for j in range(3)]
        tot = [a + b for a, b in zip(tot, v)]
        for c, x in enumerate(ln + tuple(v), 1):
            put(ws, r, c, x if x != 0 else "-", F(9, c > n - 3 or c == 1), mid("center"), None, BOX)
        ws.row_dimensions[r].height = 18
        r += 1
    for c, x in enumerate(["TOTAL", ""] + tot, 1):
        put(ws, r, c, x if x != 0 else "-", F(9, True), mid("center"), PLAIN, BOX)
    ws.row_dimensions[r].height = 20
    basis = ", ".join(f"{k} {v} %" for k, v in pct.items())
    for k, t in enumerate((
            f"Spare = used x spare percentage ({basis}), rounded up per cell. Spare cabinet space is not included.",
            "TBD under IS / non-IS: the protection concept is still blank in the Instrument Index.",
            "Computed from the Instrument Index. Do not edit: change the index and run the tool again.")):
        ws.merge_cells(start_row=r + 2 + k, start_column=1, end_row=r + 2 + k, end_column=n)
        put(ws, r + 2 + k, 1, t, F(8, color=MUTED))
    page(ws, doc, number)


def write(res, index_path, io_path, pid_owned, drafted, checks, assignment_path=None, ce_path=None, loop_path=None):
    doc = res["cfg"]["document"]
    ino, iono = doc["index_number"], doc["io_list_number"]
    owner = dict({k: PID for k in list(pid_owned) + ["tag"]}, **{k: DRAFT for k in drafted})
    drawings = sorted({(d.strip(), str(r["revision"]), str(r["status"])) for r in res["index"]
                       for d in str(r["pid_drawing"]).split(";") if d.strip()})
    wb = Workbook()
    wb.remove(wb.active)
    cover_sheet(wb, doc, "INSTRUMENT INDEX", ino, iono, drawings)
    list_sheet(wb, "Instrument Index", "INSTRUMENT INDEX", ino, doc, INDEX_HEAD, res["index"], owner)
    open_items(wb, doc, ino, res["findings"], res["notes"], checks)
    if res.get("log"):
        sheet_log(wb, doc, ino, res["log"])
    legend(wb, doc, ino, checks)
    wb.active = 1
    wb.save(index_path)
    wb = Workbook()
    wb.remove(wb.active)
    cover_sheet(wb, doc, "I/O LIST", iono, ino, drawings)
    list_sheet(wb, "IO List", "I/O LIST", iono, doc, IO_HEAD, res["io"])
    summary_sheet(wb, doc, iono, res["summary"], res["cfg"]["spare_percent"])
    wb.active = 1
    wb.save(io_path)
    if res.get("assignment") and assignment_path:
        import io_assignment
        io_assignment.write_xlsx(res, assignment_path, drawings)
    if res.get("cause_effect") and ce_path:
        import cause_effect
        cause_effect.write_xlsx(res, ce_path, drawings)
    if res.get("loops") and loop_path:
        import loop_diagram
        loop_diagram.write_xlsx(res, loop_path, drawings)
