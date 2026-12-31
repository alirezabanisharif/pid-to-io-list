"""python3 tests/test_pid_to_io.py   (or: python3 -m pytest tests)"""
import copy
import json
import os
import re
import sys
import tempfile
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import cause_effect as ce  # noqa: E402
import io_assignment as ia  # noqa: E402
import loop_diagram as ld  # noqa: E402
import pid_to_io as t  # noqa: E402

IN = os.path.join(ROOT, "examples", "input")
FLARE = os.path.join(IN, "flare-ko-drum-pid_model.json")
COL = [os.path.join(IN, f"ethanol-column-pid-{i}_model.json") for i in (1, 2)]


def row(res, tag):
    return next(r for r in res["index"] if r["tag"] == tag)


def io(res, tag):
    return [(r["io_tag"], r["signal_type"], r["system"]) for r in res["io"] if r["instrument_tag"] == tag]


def hits(res, check, tag):
    return [f for f in res["findings"] if f["check"] == check and f["item"] == tag]


def changed(edit, src=FLARE):
    """Convert a copy of an example P&ID after edit(model)."""
    m = json.load(open(src, encoding="utf-8"))
    edit(m)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "m.json")
        json.dump(m, open(p, "w", encoding="utf-8"))
        return t.convert([p])


def node(m, tag):
    return next(n for n in m["nodes"] if n.get("tag") == tag)


def test_mapping():
    r = t.convert([FLARE])
    assert io(r, "LT-0110") == [("LT-0110", "AI", "BPCS")]
    assert io(r, "LT-0111") == [("LT-0111", "AI", "SIS")]
    assert io(r, "LSLL-0111") == []                 # soft limit in the SIS, not a field switch
    assert io(r, "PI-0112A") == io(r, "LG-0110") == []
    assert io(r, "SDV-0110") == [("SDV-0110", "DO", "SIS"), ("SDV-0110-ZSO", "DI", "SIS"),
                                 ("SDV-0110-ZSC", "DI", "SIS")]
    assert len(io(r, "30-P-0004A")) == 5 and ("30-P-0004A-TRIP", "DO", "SIS") in io(r, "30-P-0004A")
    x = row(r, "LT-0110")                           # H/HH/L printed at LI-0110, measured by LT-0110
    assert [x["alarm_" + k] for k in ("LL", "L", "H", "HH")] == ["", "TBD", "TBD", "TBD"]


def test_two_sheets_and_sis_trip():
    r = t.convert(COL)
    assert io(r, "FV-0101") == [("FV-0101", "AO", "BPCS")]
    assert ("P-101A-TRIP", "DO", "SIS") in io(r, "P-101A")
    assert sum(x["tag"] == "LIC-0104" for x in r["index"]) == 1     # bubble drawn twice, one function
    assert len({x["io_tag"] for x in r["io"]}) == len(r["io"])


def test_field_switch_gives_di():
    def f(m):
        node(m, "LT-0111").update(func="LSLL", tag="LSLL-0119", loop="0119")
    assert io(changed(f), "LSLL-0119") == [("LSLL-0119", "DI", "SIS")]


def test_c1_missing_loop():
    r = changed(lambda m: node(m, "PT-0110").update(loop="", tag="PT"))
    assert hits(r, "C1", "PT")[0]["severity"] == "Error"


def test_c2_duplicate():
    r = t.convert([os.path.join(IN, "check-demo-pid_model.json")])
    assert hits(r, "C2", "PI-0203")


def test_c4():
    assert not [f for f in t.convert([FLARE])["findings"] if f["check"] == "C4"]

    def through_bpcs(m):                            # SIS trip runs through a BPCS function
        a, b = node(m, "I-0104")["id"], node(m, "UY-0101")["id"]
        m["signals"].append({"a": a, "b": b, "kind": "electric"})
    assert hits(changed(through_bpcs), "C4", "UY-0101")
    assert not hits(t.convert(COL), "C4", "LT-0105")

    def share(m):                                   # SIS transmitter also feeds a controller
        a, b = node(m, "LT-0105")["id"], node(m, "LIC-0104")["id"]
        m["signals"].append({"a": a, "b": b, "kind": "electric"})
    r = changed(share, COL[0])
    assert row(r, "LT-0105")["system"] == "SIS" and hits(r, "C4", "LT-0105")
    idx = copy.deepcopy(r["index"])
    next(x for x in idx if x["tag"] == "LT-0105")["sharing_justification"] = "Doc 123"
    assert not [f for f in t.run_checks(idx, r["io"], [], [], r["cfg"])
                if f["check"] == "C4" and f["item"] == "LT-0105"]


def test_sil_is_never_filled():
    for p in ([FLARE], COL):
        r = t.convert(p)
        assert all(x["sil_from_lopa"] == "" and x["sif_id"] == "" for x in r["index"])
        assert all(hits(r, "C5", x["tag"]) for x in r["index"]
                   if x["system"] == "SIS" and x["location"] == "Field")
    src = open(os.path.join(ROOT, "scripts", "pid_to_io.py"), encoding="utf-8").read()
    assert not re.search(r"""\[?["']sil_from_lopa["']\]?\s*=[^=]|sil_from_lopa\s*=[^=]""", src)


def test_round_trip_keeps_engineering_data():
    for ext in ("xlsx", "csv"):
        with tempfile.TemporaryDirectory() as d:
            a = t.convert([FLARE])
            x = row(a, "LT-0111")
            x.update(datasheet_no="DS-1", sil_from_lopa="SIL 2", sif_id="SIF-01", alarm_LL=350,
                     alarm_priority="LL:1", alarm_class="Safety", protection_concept="Ex ia",
                     loop_number="999")
            row(a, "SDV-0110")["io_signals"] = "DO; ZSC:DI"
            a["index"].append(dict(dict.fromkeys(t.INDEX_COLS, ""), tag="FE-0999", loop_number="0999",
                                   io_signals="none", location="Field"))
            t.save(a, d)
            b = t.convert([FLARE], os.path.join(d, "instrument_index." + ext))
            y = row(b, "LT-0111")
            assert (y["datasheet_no"], y["sil_from_lopa"], y["loop_number"]) == ("DS-1", "SIL 2", "0111")
            assert str(y["alarm_LL"]) == "350"
            assert not hits(b, "C5", "LT-0111") and not hits(b, "C8", "LT-0111")
            assert len(io(b, "SDV-0110")) == 2
            assert row(b, "FE-0999")["loop_number"] == "0999"
            assert next(z for z in b["io"] if z["io_tag"] == "LT-0111")["is_circuit"] == "IS"
            t.save(b, d)                             # index alone gives the same I/O List
            c = t.convert([], os.path.join(d, "instrument_index." + ext))
            assert [{k: str(v) for k, v in z.items()} for z in c["io"]] == \
                   [{k: str(v) for k, v in z.items()} for z in b["io"]]


def test_cover_data_survives_the_round_trip():
    cfg = t.load_config(os.path.join(IN, "project-flare.json"))
    with tempfile.TemporaryDirectory() as d:
        t.save(t.convert([FLARE], cfg=cfg), d)
        doc = t.convert([FLARE], os.path.join(d, "instrument_index.xlsx"))["cfg"]["document"]
        for k in ("company", "client", "project", "project_no", "unit", "index_number", "io_list_number",
                  "revisions"):
            assert doc[k] == cfg["document"][k], k


def test_every_field_is_printed():
    import epc_workbook as e
    assert [f[0] for _, fs in e.INDEX_HEAD for f in fs] == t.INDEX_COLS
    assert [f[0] for _, fs in e.IO_HEAD for f in fs] == t.IO_COLS


def test_empty_columns_are_hidden_in_the_io_list_only():
    from openpyxl import load_workbook
    with tempfile.TemporaryDirectory() as d:
        t.save(t.convert([FLARE]), d)
        def hidden(f, sheet):
            ws = load_workbook(os.path.join(d, f))[sheet]
            return {c.value for c in ws[5] if ws.column_dimensions[c.column_letter].hidden}
        assert hidden("instrument_index.xlsx", "Instrument Index") == set(), "the engineer fills these in"
        assert {"segment", "cabinet", "channel"} <= hidden("io_list.xlsx", "IO List")


def test_machine_without_a_tag():
    g = json.load(open(MOT, encoding="utf-8"))
    for n in g["nodes"]:
        if n["type"] == "Equipment":
            n.pop("tag", None)
            n["name"] = n.get("name") or "Screw conveyor"
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "g.json")
        json.dump(g, open(p, "w", encoding="utf-8"))
        r = t.convert([p])
    motors = [x for x in r["index"] if x["instrument_type"].startswith("Motor")]
    assert motors and all(x["tag"].startswith("M-") for x in motors)
    assert any("has no tag" in n[2] for n in r["notes"])


def junction_graph():
    """Two PLC panels with a data link, and a junction diamond joining a field switch,
    a status switch, the panel and the pump."""
    inst = lambda tag, loc="field": {"id": tag, "type": "Instrument", "tag": tag, "attributes": {"location": loc}}
    nodes = [inst("HS-1B"), inst("XC-1B", "plc"), inst("XC-1A", "plc"), inst("HS-1A"), inst("YSX-1A"),
             {"id": "J1", "type": "Instrument", "attributes": {"location": "field"}},
             {"id": "PU-1", "type": "Equipment", "tag": "PU-1", "kind": "centrifugal_pump"},
             inst("FIT-9")]
    sig = lambda a, b, k="electric": {"source": a, "target": b, "type": "SIGNAL_TO", "attributes": {"kind": k}}
    edges = [sig("HS-1B", "XC-1B"), sig("XC-1B", "XC-1A", "software"), sig("XC-1A", "J1"),
             sig("HS-1A", "J1"), sig("J1", "YSX-1A"), sig("J1", "PU-1")]
    return {"format": "pid-graph/1", "sheets": [{"page": 1, "number": "D-1"}], "nodes": nodes, "edges": edges}


def convert_graph(g, scope="typical"):
    cfg = t.load_config()
    cfg["io_scope"] = scope
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "g.json")
        json.dump(g, open(p, "w", encoding="utf-8"))
        return t.convert([p], cfg=cfg)


def test_junction_joins_every_line():
    r = convert_graph(junction_graph())
    assert row(r, "HS-1A")["system"] == "BPCS", "a switch on the junction is wired to the panel"
    assert row(r, "YSX-1A")["system"] == "BPCS", "however the reader drew the line"


def test_data_link_between_two_panels():
    r = convert_graph(junction_graph())
    for tag in ("XC-1A", "XC-1B"):
        assert [x[1] for x in io(r, tag)] == ["SL"], tag


def test_drawn_scope_lists_only_drawn_signals():
    r = convert_graph(junction_graph(), "drawn")
    assert [x[1] for x in io(r, "PU-1")] == ["DO"], "one drawn command line, one command"
    assert not io(r, "FIT-9"), "no signal drawn: probable, not in the I/O List"
    assert any(p[0] == "FIT-9" for p in r["probable"]) and any(p[0] == "PU-1" for p in r["probable"])
    typical = convert_graph(junction_graph())
    assert len(io(typical, "PU-1")) > 1, "the default keeps the motor typical"


SHEETS = os.path.join(ROOT, "examples", "datasheets", "sample-readings.json")


def readings(edit):
    """Convert the column with an edited copy of the sample readings."""
    d = json.load(open(SHEETS, encoding="utf-8"))
    edit(d["datasheets"])
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "r.json")
        json.dump(d, open(p, "w", encoding="utf-8"))
        return t.convert(COL, sheets=[p])


def test_datasheets_fill_blank_fields():
    r = t.convert(COL, sheets=[SHEETS])
    x = row(r, "FT-0101")
    assert (x["datasheet_no"], x["range_max"], x["range_units"], x["protection_concept"]) == \
           ("DS-FT-0101", 12000, "kg/h", "Ex ia")
    assert x["instrument_type"].startswith("Differential")
    assert next(z for z in r["io"] if z["io_tag"] == "FT-0101")["is_circuit"] == "IS"
    assert row(r, "FT-0202")["datasheet_no"] == ""
    with tempfile.TemporaryDirectory() as d:
        t.save(r, d)                                 # with the Data Sheet Log sheet
        assert os.path.getsize(os.path.join(d, "instrument_index.xlsx")) > 0
    assert all(z["source"].startswith("sample-datasheets.pdf, p. ") for z in r["log"])


def test_datasheet_conflicts_are_reported_not_applied():
    r = t.convert(COL, sheets=[SHEETS])
    assert row(r, "FV-0101")["fail_position"] == "FC"             # the data sheet says fail open
    assert [f["severity"] for f in hits(r, "C9", "FV-0101")] == ["Error"]
    assert not hits(r, "C9", "FT-0101")
    with tempfile.TemporaryDirectory() as d:
        a = t.convert(COL)
        row(a, "FT-0101").update(range_min=0, range_max="10 000", range_units="kg/h")
        t.save(a, d)
        b = t.convert(COL, os.path.join(d, "instrument_index.xlsx"), sheets=[SHEETS])
        assert row(b, "FT-0101")["range_max"] == "10 000" and hits(b, "C9", "FT-0101")
    r = readings(lambda s: s[0]["values"].update(line_or_equipment="OTHER"))
    assert hits(r, "C9", "FT-0101") and row(r, "FT-0101")["line_or_equipment"] != "OTHER"
    r = readings(lambda s: s[0].update(tags=["FT-9999"]))
    assert hits(r, "C9", "FT-9999") and not [x for x in r["index"] if x["tag"] == "FT-9999"]


def test_certified_sil_is_not_the_target_sil():
    r = t.convert(COL, sheets=[SHEETS])
    assert row(r, "LT-0105")["sil_from_lopa"] == "" and hits(r, "C5", "LT-0105")
    assert [x["value"] for x in r["log"] if x["field"] == "sil_capability"] == ["SIL 2 capable (IEC 61508)"]
    try:
        readings(lambda s: s[0]["values"].update(sil_from_lopa="SIL 2"))
    except SystemExit as e:
        assert "sil_capability" in str(e)
    else:
        raise AssertionError("sil_from_lopa from a data sheet was accepted")


def test_numbers_compare():
    import datasheets as d
    assert d.same("range_max", "12 000", 12000) and d.same("range_max", "1,800", 1800)
    assert d.same("range_max", "0,5", 0.5) and not d.same("range_max", 10, 100)
    assert d.same("range_units", "\u00b0C", "degC") and d.same("fail_position", "Fail closed", "FC")


def test_is_circuit():
    f = t.is_circuit
    assert [f("Ex ia"), f("Ex ib IIC T4"), f("ia"), f("Ex d"), f("none"), f(""), f("TBD")] == \
           ["IS", "IS", "IS", "non-IS", "non-IS", "TBD", "TBD"]


def test_bad_io_signals_reported():
    a = t.convert([FLARE])
    row(a, "LT-0110")["io_signals"] = "4-20"
    _, bad = t.build_io(a["index"], a["cfg"])
    assert bad[0][0] == "LT-0110"


def test_spare_and_totals():
    r = t.convert(COL)
    assert sum(s["used"] for s in r["summary"]) == len(r["io"])
    s = next(s for s in r["summary"] if (s["system"], s["signal_type"]) == ("BPCS", "AI"))
    assert (s["used"], s["spare"], s["total"]) == (7, 2, 9)          # 7 x 20 % = 1.4 -> 2


def test_unknown_format_is_refused():
    try:
        changed(lambda m: m.update(format="pid-model/2"))
    except SystemExit as e:
        assert "pid-model/2" in str(e)
    else:
        raise AssertionError("pid-model/2 was accepted")


def test_reader_graph():
    r = t.convert([os.path.join(IN, "check-demo-graph.json")])
    assert io(r, "LV-0201") == [("LV-0201", "AO", "BPCS")]
    assert any(n[1] == "40-P-0201" for n in r["notes"])


def test_template_columns():
    for name, cols in (("instrument_index", t.INDEX_COLS), ("io_list", t.IO_COLS)):
        with open(os.path.join(ROOT, "templates", name + "_template.csv"), encoding="utf-8") as fh:
            assert fh.readline().strip().split(",") == cols
    r = t.convert([], os.path.join(ROOT, "templates", "instrument_index_template.csv"))
    assert io(r, "FT-101") == [("FT-101", "AI", "BPCS")] and r["io"][0]["is_circuit"] == "IS"


FILLED = os.path.join(IN, "ethanol-index-protection-filled.csv")


def assigned(index=None, old=None, hw=None, edit=None):
    """Assign the ethanol column; old = result of an earlier run, edit = change to its register."""
    hw = dict(ia.load_hardware(), **(hw or {}))
    with tempfile.TemporaryDirectory() as d:
        i = FILLED
        if index:
            i = os.path.join(d, "i.csv")
            t.write_csv(i, t.INDEX_COLS, index)
        o = None
        if old:
            reg = copy.deepcopy(old["assignment"]["register"])
            if edit:
                edit(reg)
            o = os.path.join(d, "o.csv")
            t.write_csv(o, ia.COLS, reg)
        return t.convert([], i, hardware=hw, assignment=o)


def where(res):
    return {s["io_tag"]: (s["cabinet"], s["rack"], s["slot"], s["channel"]) for s in res["io"]}


def index_rows():
    return t.read_table(FILLED)


def test_assignment_every_signal_once():
    r = assigned()
    w = where(r)
    assert len(w) == len(r["io"]) == 35 and all(all(v) for v in w.values()) and len(set(w.values())) == 35
    used = {s["io_tag"]: (s["cabinet"], s["rack"], s["slot"], s["channel"])
            for s in r["assignment"]["register"] if s["io_tag"]}
    assert used == w
    assert not [f for f in r["findings"] if f["check"] in ("C10", "C11", "C12", "C13", "C14")
                and f["severity"] != "Info"]


def test_assignment_separation():
    r = assigned()
    cab, card = {}, {}
    for s in r["io"]:
        cab.setdefault(s["cabinet"], set()).add(s["system"])
        card.setdefault((s["cabinet"], s["rack"], s["slot"]), set()).add(
            (s["system"], s["signal_type"], s["is_circuit"]))
    assert all(len(v) == 1 for v in cab.values()) and all(len(v) == 1 for v in card.values())
    w = where(r)
    for a in ("P-101", "P-102"):                          # duty and standby pump
        for k in ("RUN", "START", "TRIP"):
            assert w[f"{a}A-{k}"][:3] != w[f"{a}B-{k}"][:3]


def test_assignment_voted_transmitters():
    idx = index_rows()
    lt = next(x for x in idx if x["tag"] == "LT-0105")
    lt.update(redundancy="2oo3", sif_id="SIF-01")
    for n in ("LT-0106", "LT-0107"):
        idx.append(dict(lt, tag=n))
    r = assigned(idx)
    w = where(r)
    assert len({w[n][:3] for n in ("LT-0105", "LT-0106", "LT-0107")}) == 3

    def together(reg):                                    # the engineer puts two of them on one card
        a = next(x for x in reg if x["io_tag"] == "LT-0106")
        a["io_tag"] = ""
        k = next(x for x in reg if x["io_tag"] == "LT-0105")
        free = next(x for x in reg if (x["cabinet"], x["rack"], x["slot"]) ==
                    (k["cabinet"], k["rack"], k["slot"]) and not x["io_tag"])
        free["io_tag"] = "LT-0106"
    r2 = assigned(idx, r, edit=together)
    assert [f["severity"] for f in r2["findings"] if f["check"] == "C12"] == ["Error"]


def test_assignment_is_stable():
    r = assigned()
    w = where(r)
    assert where(assigned(old=r)) == w
    idx = [x for x in index_rows() if x["tag"] != "FT-0101"]
    idx.insert(0, dict(next(x for x in index_rows() if x["tag"] == "PT-0103"), tag="AT-0001"))
    w2 = where(assigned(idx, r))
    assert "FT-0101" not in w2 and w2["AT-0001"]
    assert all(w2[k] == v for k, v in w.items() if k != "FT-0101")


def test_assignment_changed_signal_moves():
    r = assigned()
    idx = index_rows()
    next(x for x in idx if x["tag"] == "PT-0103")["protection_concept"] = "Ex d"
    r2 = assigned(idx, r)
    assert where(r2)["PT-0103"][:3] != where(r)["PT-0103"][:3]
    assert any(f["check"] == "C10" and f["severity"] == "Warning" and f["item"] == "PT-0103" for f in r2["findings"])


def test_assignment_spares():
    r = assigned()
    for g, cs in ia.groups(r["assignment"]["cards"]).items():
        used = sum(len(c.ch) for c in cs)
        assert sum(c.size for c in cs) - used >= 0.2 * used, g
    idx = index_rows()
    pt = next(x for x in idx if x["tag"] == "PT-0103")
    idx += [dict(pt, tag=f"PT-9{n:03d}") for n in range(300)]
    r = assigned(idx)
    z = next(x for x in r["assignment"]["sizing"] if x["system"] == "BPCS")
    assert z["used"] == 329 and z["io_cabinets"] == -(-z["racks"] // 3) and z["marshalling_cabinets"] > 1
    assert len(set(where(r).values())) == 335
    assert not [f for f in r["findings"] if f["check"] == "C13" and f["severity"] != "Info"]


def test_assignment_open_protection_is_reported():
    idx = index_rows()
    for x in idx:
        x["protection_concept"] = ""
    assert any(f["check"] == "C14" for f in assigned(idx)["findings"])


def test_assignment_bad_channel():
    r = assigned()

    def twice(reg):
        next(x for x in reg if x["io_tag"] == "FT-0101")["channel"] = 99
    r2 = assigned(old=r, edit=twice)
    assert where(r2)["FT-0101"][3] <= 8
    assert any(f["check"] == "C10" and f["severity"] == "Error" for f in r2["findings"])


def test_assignment_excel_round_trip():
    r = assigned()
    with tempfile.TemporaryDirectory() as d:
        t.save(r, d)
        r2 = t.convert([], os.path.join(d, "instrument_index.xlsx"), hardware=ia.load_hardware(),
                       assignment=os.path.join(d, "io_assignment.xlsx"))
    assert where(r2) == where(r)
    assert not [f for f in r2["findings"] if f["check"] == "C10"]


def ce_run(src=FLARE, edit=None, last=None, change=None):
    """Cause and effect of an example; edit(model) before, change(relations) on the last issue."""
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for n, f in enumerate(src if isinstance(src, list) else [src]):
            m = json.load(open(f, encoding="utf-8"))
            if edit:
                edit(m)
            paths.append(os.path.join(d, f"{n}.json"))
            json.dump(m, open(paths[-1], "w", encoding="utf-8"))
        old = True
        if last:
            rel = copy.deepcopy(last["cause_effect"]["relations"])
            if change:
                change(rel)
            old = os.path.join(d, "last.csv")
            t.write_csv(old, ce.COLS, rel)
        return t.convert(paths, cause_effect=old)


def rels(res, logic):
    return {(r["cause"], r["limit"], r["effect"]): r for r in res["cause_effect"]["relations"] if r["logic"] == logic}


def test_ce_interlock_from_pid():
    r = rels(ce_run(), "I-0104")
    assert {k: v["action"] for k, v in r.items()} == {
        ("LSLL-0111", "LL", "30-P-0004A"): "OFF", ("LSLL-0111", "LL", "30-P-0004B"): "OFF",
        ("LSLL-0111", "LL", "SDV-0110"): "CL"}
    v = r[("LSLL-0111", "LL", "30-P-0004A")]
    assert (v["sensor"], v["output_signal"], v["system"]) == ("LT-0111", "30-P-0004A-TRIP", "SIS")


def test_ce_two_sheets():
    r = ce_run(COL)
    assert {(x["logic"], x["effect"]) for x in r["cause_effect"]["relations"]} == {
        ("I-0106", "P-102A"), ("I-0106", "P-102B"), ("I-0205", "P-101A"), ("I-0205", "P-101B")}


def test_ce_start_stop_logic_is_not_guessed():
    r = rels(ce_run(), "UY-0101")                        # H and HH start the pumps, L stops them: only in a note
    assert len(r) == 6 and {v["action"] for v in r.values()} == {"TBD"}


def test_ce_fail_open_valve_opens():
    def fo(m):
        next(n for n in m["nodes"] if n.get("tag") == "SDV-0110")["fail"] = "FO"
    assert rels(ce_run(edit=fo), "I-0104")[("LSLL-0111", "LL", "SDV-0110")]["action"] == "OP"


def test_ce_sil_is_copied_never_filled():
    r = ce_run()
    assert all(not x["cause_sil"] and not x["effect_sil"] for x in r["cause_effect"]["relations"])


def test_ce_interlock_without_effect_or_cause():
    def cut(m, end):
        ids = {n["id"] for n in m["nodes"] if n.get("tag") == "I-0104"}
        m["signals"] = [s for s in m["signals"] if s[end] not in ids]
    assert any("without an effect" in f["finding"] for f in hits(ce_run(edit=lambda m: cut(m, "a")), "C15", "I-0104"))
    assert any("without a cause" in f["finding"] for f in hits(ce_run(edit=lambda m: cut(m, "b")), "C15", "I-0104"))


def test_ce_edits_are_kept_and_differences_reported():
    first = ce_run()

    def fill(rel):
        for x in rel:
            if x["logic"] == "UY-0101":
                x["action"] = {"H": "ON", "HH": "ON", "L": "OFF"}[x["limit"]]
            x["reset"] = "Manual"
        rel.append(dict(rel[0], cause="HS-0999", limit="", source="Engineer"))
    r = ce_run(last=first, change=fill)
    u = rels(r, "UY-0101")
    assert u[("LI-0110", "H", "30-P-0004A")]["action"] == "ON" and u[("LI-0110", "L", "30-P-0004A")]["action"] == "OFF"
    assert all(x["reset"] == "Manual" for x in r["cause_effect"]["relations"])
    assert [f["severity"] for f in r["findings"] if f["check"] == "C18" and "HS-0999" in f["item"]] == ["Warning"]

    def no_sdv(m):
        i = next(n["id"] for n in m["nodes"] if n.get("tag") == "SDV-0110")
        m["signals"] = [s for s in m["signals"] if s["b"] != i]
    r = ce_run(edit=no_sdv, last=first)
    assert [f["severity"] for f in r["findings"] if f["check"] == "C18" and "SDV-0110" in f["item"]] == ["Error"]
    assert ("LSLL-0111", "LL", "SDV-0110") in rels(r, "I-0104")          # a trip never disappears silently


def test_ce_action_against_fail_position():
    def wrong(rel):
        next(x for x in rel if x["effect"] == "SDV-0110")["action"] = "OP"
    r = ce_run(last=ce_run(), change=wrong)
    assert any(f["check"] == "C16" and "SDV-0110" in f["item"] and "fails the other way" in f["finding"]
               for f in r["findings"])


def test_ce_several_limits_on_a_trip_stay_open():
    def direct(m):                                       # the transmitter with H and L goes straight into the interlock
        n = next(n for n in m["nodes"] if n.get("tag") == "LSLL-0111")
        n.update(tag="LI-0111", func="LI", extra="H/L")
    r = rels(ce_run(edit=direct), "I-0104")
    assert {k[1] for k in r} == {"H", "L"} and {v["action"] for v in r.values()} == {"TBD"}


def test_ce_excel_round_trip():
    r = t.convert([FLARE], cause_effect=True)
    with tempfile.TemporaryDirectory() as d:
        t.save(r, d)
        r2 = t.convert([FLARE], os.path.join(d, "instrument_index.xlsx"),
                       cause_effect=os.path.join(d, "cause_effect.xlsx"))
    assert r2["cause_effect"]["relations"] == r["cause_effect"]["relations"]
    assert not [f for f in r2["findings"] if f["check"] == "C18"]


LOOP_DATA = os.path.join(IN, "ethanol-loop-data-filled.csv")


def loop_run(src=COL, index=FILLED, change=None, edit=None):
    with tempfile.TemporaryDirectory() as d:
        paths = []
        for n, f in enumerate(src):
            m = json.load(open(f, encoding="utf-8"))
            if edit:
                edit(m)
            paths.append(os.path.join(d, f"{n}.json"))
            json.dump(m, open(paths[-1], "w", encoding="utf-8"))
        old = True
        if change:
            rows = ld.read(LOOP_DATA)
            change({r["io_tag"]: r for r in rows})
            old = os.path.join(d, "l.csv")
            t.write_csv(old, ld.COLS, rows)
        return t.convert(paths, index, hardware=ia.load_hardware(), loops=old)


def loop(res, name):
    return next(x for x in res["loops"]["loops"] if x["loop"] == name)


def test_loops_every_signal_on_one_sheet():
    r = loop_run()
    on = [s["io_tag"] for x in r["loops"]["loops"] for s in x["signals"]]
    assert sorted(on) == sorted(s["io_tag"] for s in r["io"]) and len(on) == len(set(on))
    assert [d["io_tag"] for d in r["loops"]["data"]] == on


def test_loops_content():
    r = loop_run()
    f = loop(r, "F-0101")
    assert [s["io_tag"] for s in f["signals"]] == ["FT-0101", "FV-0101"] and f["title"].startswith("Flow control")
    assert set(f["links"]) == {("FT-0101", "FIC-0101"), ("FIC-0101", "FV-0101")}
    trip = loop(r, "L-0105")
    assert trip["title"].startswith("Level low-low trip")
    assert ("LSLL-0105", "to", "I-0106 (P-102A, P-102B)") in {
        (q[0], "from" if q[2] else "to", q[1]) for q in trip["refs"]}


def test_loops_shutdown_valve_has_its_own_sheet():
    r = loop_run([FLARE], None)
    assert [s["io_tag"] for s in loop(r, "SDV-0110")["signals"]] == ["SDV-0110-ZSO", "SDV-0110-ZSC", "SDV-0110"]
    assert [s["io_tag"] for s in loop(r, "L-0110")["signals"]] == ["LT-0110"]


def test_loops_wiring_is_not_invented():
    r = loop_run()
    assert all(not d[k] for d in r["loops"]["data"] for k in ld.INPUT)
    assert "junction box" in hits(r, "C19", "F-0101")[0]["finding"]


def test_loops_filled_data_is_drawn():
    r = loop_run(change=lambda d: None)
    assert not hits(r, "C19", "F-0101") and not [f for f in r["findings"] if f["check"] in ("C20", "C21")]
    x = loop(r, "F-0101")
    s = ld.sheet(x, x["signals"], 1, 1, r, 1, 1).svg()
    for word in ("JB-101", "MC-101", "FT-0101-1", "ISO-FT-0101", "REV", "BPCS-CAB-01"):
        assert word in s, word


def test_loops_double_use_and_mixing():
    def bad(d):
        d["FV-0101"]["jb_term_1"] = d["FT-0101"]["jb_term_1"]
        d["TV-0102"]["pair"] = d["TT-0102"]["pair"]
        d["P-101A-RUN"].update(jb_no="JB-101", multicable="MC-101", pair="99")
    f = [(x["severity"], x["item"], x["finding"]) for x in loop_run(change=bad)["findings"] if x["check"] == "C21"]
    assert any(s == "Error" and "terminal 1 used" in w for s, i, w in f)
    assert any(s == "Error" and i == "MC-101" and "pair" in w for s, i, w in f)
    assert any(s == "Error" and i == "MC-101" and "IS and non-IS" in w for s, i, w in f)
    assert any(s == "Warning" and i == "JB-101" and "IS and non-IS" in w for s, i, w in f)


def test_loops_removed_signal_and_moved_channel():
    def no_ft(m):
        ids = {n["id"] for n in m["nodes"] if n.get("tag") == "FT-0101"}
        m["signals"] = [s for s in m["signals"] if s["a"] not in ids]
        m["nodes"] = [n for n in m["nodes"] if n["id"] not in ids]
        m["edges"] = [e for e in m["edges"] if not ids & {e["a"], e["b"]}]
        for p in m["pieces"]:
            p["nodes"] = [i for i in p["nodes"] if i not in ids]
    idx = [x for x in index_rows() if x["tag"] != "FT-0101"]
    with tempfile.TemporaryDirectory() as d:
        i = os.path.join(d, "i.csv")
        t.write_csv(i, t.INDEX_COLS, idx)
        r = loop_run(index=i, change=lambda d: None, edit=no_ft)
    f = hits(r, "C20", "FT-0101")
    assert f and "JB-101" in f[0]["finding"]
    assert any(x["check"] == "C20" and "channel changed" in x["finding"] for x in r["findings"])


def sheets(res):
    return [(x, ld.sheet(x, x["signals"], 1, 1, res, 1, 1)) for x in res["loops"]["loops"]]


def test_loops_agree_with_the_raw_pid():
    """Read the P&ID files again, without the converter, and look for every signal line on the sheets."""
    for src, r in ((COL, loop_run(change=lambda d: None)), ([FLARE], loop_run([FLARE], None))):
        words = [{o[3] for o in p.ops if o[0] == "t"} for _, p in sheets(r)]
        flat = [" ".join(w) for w in words]
        for s in r["io"]:
            on = [i for i, w in enumerate(words) if s["io_tag"] + "-1" in w]
            assert len(on) == 1, s["io_tag"]
            assert {s["cabinet"], f"{s['rack']}   slot {s['slot']}", f"channel {s['channel']}"} <= words[on[0]], s["io_tag"]
        n = 0
        for f in src:
            m = json.load(open(f, encoding="utf-8"))
            N = {x["id"]: x.get("tag") or x.get("owner") for x in m["nodes"]}
            for e in m["signals"]:
                a, b = (re.sub(r"^\d+-(?=[A-Z]{2})", "", N[e[k]]).split("-") for k in "ab")
                assert any(all(q in w for q in a + b) for w in flat), (a, b)
                n += 1
            for x in m["nodes"]:
                if x["kind"] == "fe":
                    assert any({"FE", x["inst"].split("-")[1]} <= w for w in words), x["inst"]
        assert n


def test_loops_texts_do_not_overlap():
    from vector import width
    for r in (loop_run(), loop_run(change=lambda d: None), loop_run([FLARE], None)):
        for x, p in sheets(r):
            box = []
            for o in p.ops:
                if o[0] == "t" and o[3]:
                    _, a, y, s, size, bold, anchor, _ = o
                    w = width(s, size, bold)
                    a -= {"start": 0, "middle": w / 2, "end": w}[anchor]
                    box.append((a, y - 0.36 * size, a + w, y + 0.36 * size, s))
                    assert 10 <= a and a + w <= 410.01 and 10 <= y <= 287, (x["loop"], s)
            for i, a in enumerate(box):
                for b in box[i + 1:]:
                    assert a[2] <= b[0] + 0.05 or b[2] <= a[0] + 0.05 or a[3] <= b[1] + 0.05 or b[3] <= a[1] + 0.05, \
                        (x["loop"], a[4], b[4])


def test_loops_files_and_round_trip():
    r = loop_run(change=lambda d: None)
    with tempfile.TemporaryDirectory() as d:
        t.save(r, d)
        pdf = open(os.path.join(d, "loop_diagrams.pdf"), "rb").read()
        assert pdf.startswith(b"%PDF") and pdf.count(b"/Type/Page/") == len(r["loops"]["loops"])
        assert len(os.listdir(os.path.join(d, "loops"))) == len(r["loops"]["loops"])
        a = [{k: str(v) for k, v in x.items()} for x in r["loops"]["data"]]
        assert ld.read(os.path.join(d, "loop_data.xlsx")) == a


SOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "solenoid-graph.json")          # a made-up sheet with habits of real EPC drawings


def test_solenoid_and_position_switch_with_their_own_tags():
    r = t.convert([SOL])
    tags = {s["io_tag"]: (s["signal_type"], s["system"]) for s in r["io"]}
    assert not [k for k in tags if k.startswith("XV-501")], "the valve must not count its solenoid and switches again"
    assert tags["XY-501"] == ("DO", "SIS") and tags["ZSO-501"] == ("DI", "SIS") and tags["LT-501"] == ("AI", "SIS")
    assert not hits(r, "C2", "ZSO-501"), "a device and the function it reports to can share one tag"


def test_project_logic_letters():
    r = t.convert([SOL], cause_effect=True)
    assert "logic_letters" in hits(r, "C15", "E-501")[0]["finding"]
    cfg = t.load_config()
    cfg["logic_letters"]["trip"].append("E")
    r = t.convert([SOL], cfg=cfg, cause_effect=True, loops=True)
    rel = {(x["cause"], x["effect"]): x for x in r["cause_effect"]["relations"]}
    assert rel["LSLL-501", "XV-501"]["action"] == "CL" and rel["LSLL-501", "XV-501"]["output_signal"] == "XY-501"
    assert rel["LSLL-501", "P-501"]["action"] == "OFF" and ("HS-501", "XV-501") in rel
    assert not [f for f in r["findings"] if f["check"] == "C15" and f["severity"] == "Error"]
    wired = [s["io_tag"] for x in r["loops"]["loops"] for s in x["signals"]]
    assert sorted(wired) == sorted(s["io_tag"] for s in r["io"])


MOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "motor-graph.json")        # made up


def test_outputs_with_tags_of_their_own():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "own-tags-graph.json")     # made up
    cfg = t.load_config()
    assert "logic_letters" in hits(t.convert([p], cfg=cfg, cause_effect=True), "C15", "UX-8")[0]["finding"]
    cfg["logic_letters"]["trip"].append("UX")
    r = t.convert([p], cfg=cfg, cause_effect=True, loops=True)
    io = {s["io_tag"]: s for s in r["io"]}
    assert io["PY-7"]["signal_type"] == "AO" and io["PY-7"]["system"] == "BPCS" and "PV-7" not in io
    assert (io["PY-7"]["from"], io["PY-7"]["to"]) == ("BPCS", "Field") and (io["PT-7"]["from"], io["PT-7"]["to"]) == ("Field", "BPCS")
    assert io["MXS-8"]["signal_type"] == io["UA-8"]["signal_type"] == "DO" and io["MXS-8"]["system"] == "SIS"
    assert "P-8-TRIP" not in io and "P-8-RUN" in io and io["P-8-RUN"]["from"] == "MCC"
    rel = {(x["cause"], x["effect"]): x for x in r["cause_effect"]["relations"]}
    assert rel["LSLL-8", "P-8"]["action"] == "OFF" and rel["LSLL-8", "P-8"]["output_signal"] == "MXS-8"
    assert sorted(s["io_tag"] for x in r["loops"]["loops"] for s in x["signals"]) == sorted(io)


def test_io_list_carries_range_and_limits():
    r = t.convert(COL, FILLED)
    s = next(x for x in r["io"] if x["io_tag"] == "FT-0101")
    i = next(x for x in r["index"] if x["tag"] == "FT-0101")
    for c in ("range_min", "range_max", "range_units", "service_description", "pid_drawing", *t.ALARMS):
        assert s[c] == i[c], c
    assert not [x for x in r["io"] if x["signal_type"] == "DO" and x["range_max"]]


def test_unnumbered_diamond_is_a_junction():
    node = lambda i, tag, loc: {"id": i, "type": "Instrument", "tag": tag, "attributes": {"location": loc}, "provenance": [{"page": 1}]}
    for name in ("", "I"):                               # two pumps, two diamonds that carry no number
        g = {"format": "pid-graph/1", "sheets": [{"page": 1, "number": "X"}], "nodes": [], "edges": []}
        for n in "12":
            g["nodes"] += [{"id": "PU-" + n, "type": "Equipment", "kind": "pump", "tag": "PU-" + n, "provenance": [{"page": 1}]},
                           node("I" + n, name, "plc"), node("XC-" + n, "XC-" + n, "plc"), node("HS-" + n, "HS-" + n, "field"),
                           node("SC-" + n, "SC-" + n, "field")]
            g["edges"] += [{"type": "SIGNAL_TO", "source": a + n, "target": b + n} for a, b in
                           (("XC-", "I"), ("I", "XC-"), ("HS-", "I"), ("I", "SC-"), ("SC-", "PU-"))]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "g.json")
            with open(p, "w") as fh:
                json.dump(g, fh)
            r = t.convert([p], loops=True)
        io = {s["io_tag"]: (s["signal_type"], s["system"]) for s in r["io"]}
        assert io["SC-1"] == ("AO", "BPCS") and io["HS-1"] == ("DI", "BPCS")
        assert not [x for x in r["index"] if x["tag"] == "I"] and len(r["index"]) == 8
        assert not [x for x in r["loops"]["loops"] if {"SC-1", "SC-2"} <= {s["io_tag"] for s in x["signals"]}], "pumps stay apart"


def test_loop_number_can_start_with_a_letter():
    assert t.split_tag("HS-R11") == ("HS", "R11") and t.split_tag("30-PI-A1") == ("PI", "A1")
    assert t.split_tag("FT-101A") == ("FT", "101A") and t.split_tag("LSHH0111") == ("LSHH", "0111")
    assert t.split_tag("SEA CAN") == ("", "") and t.split_tag("LT") == ("LT", "")


def test_motor_signals_follow_what_is_drawn():
    r = t.convert([MOT], loops=True)
    io = {s["io_tag"]: s["signal_type"] for s in r["io"]}
    of = lambda m: sorted(k[len(m) + 1:] for k in io if k.startswith(m + "-"))
    assert of("PU-7") == ["START", "STOP"] and io["YS-7A"] == io["YS-7B"] == "DI", "run and fault have tags of their own"
    assert io["SC-7"] == "AO"
    assert of("P-601A") == ["FLT", "START", "STOP"], "one status drawn: the other one stays"
    assert of("P-601B") == ["FLT", "RUN", "SPEED", "START", "STOP"], "the status of pump A is not that of pump B"
    assert io["P-601B-SPEED"] == "AO"
    assert not [k for k in io if "-9" in k], "a local switch wired to its motor is no PLC signal"


def one(**kw):
    """I/O rows of one hand-made index row."""
    r = dict(dict.fromkeys(t.INDEX_COLS, ""), tag="XX-1", loop_number="1", location="Field", system="BPCS", **kw)
    return r, t.build_io([r], t.load_config())[0]


def test_every_row_says_what_its_signal_is():
    r = t.convert(COL)
    assert [s["no"] for s in r["io"]] == list(range(1, len(r["io"]) + 1))
    say = {s["io_tag"]: s["signal_description"] for s in r["io"]}
    assert (say["P-101A-RUN"], say["P-101A-START"], say["FV-0101"]) == ("Running", "Start command", "Valve position")
    assert not [s for s in r["io"] if not s["signal_description"] or not s["instrument_type"]]
    keys = Counter((s["service_description"], s["signal_description"], s["instrument_tag"]) for s in r["io"])
    assert max(keys.values()) == 1, "no two rows read the same"


def test_motor_operated_valve():
    g = json.load(open(SOL, encoding="utf-8"))
    n = next(n for n in g["nodes"] if n.get("kind") == "on_off_valve")
    n["kind"] = "motor_operated_valve"
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "g.json")
        json.dump(g, open(p, "w", encoding="utf-8"))
        a, b = t.convert([SOL]), t.convert([p])
    assert "OPEN:DO" not in row(a, n["tag"])["io_signals"]
    assert set(row(b, n["tag"])["io_signals"].split("; ")) <= {"OPEN:DO", "CLOSE:DO", "ZSO:DI", "ZSC:DI", "none"}
    cfg = t.load_config()
    assert t.parse_signals(cfg["signals"]["motor_valve"])[:2] == [("OPEN", "DO", ""), ("CLOSE", "DO", "")]


def test_range_set_point_and_normal_state():
    _, a = one(io_signals="AO", instrument_type="Control valve", range_min=0, range_max=500, range_units="kg/h")
    assert (a[0]["range_min"], a[0]["range_max"], a[0]["range_units"]) == ("0", "100", "%"), "the output, not the process"
    _, a = one(io_signals="DI", instrument_type="Level switch", function="SHH", contact="NC", set_point=5)
    assert (a[0]["contact"], a[0]["signal_description"], a[0]["set_point"]) == ("NC", "High-high contact", 5)
    r, a = one(io_signals="AI", instrument_type="Flow transmitter")
    assert a[0]["range_max"] == "TBD", "open, not blank"
    f = [x["finding"] for x in t.run_checks([r], a, [], [], t.load_config()) if x["check"] == "C3"]
    assert "range_min" in f[0] and "range_units" in f[0]


def test_power_supply():
    assert one(io_signals="AI", measured_variable="F")[1][0]["power_supply"].startswith("2-wire")
    assert one(io_signals="AI", measured_variable="A")[1][0]["power_supply"] == "TBD", "an analyser is not assumed to be loop powered"
    assert one(io_signals="AI", measured_variable="A", power_supply="4-wire, 230 VAC")[1][0]["power_supply"] == "4-wire, 230 VAC"


def test_rtd_tc_and_serial_signals():
    ix = t.read_table(FILLED)
    tags = [x["tag"] for x in ix if x["io_signals"] == "AI"]
    next(x for x in ix if x["tag"] == tags[0])["io_signals"] = "RTD"
    next(x for x in ix if x["tag"] == tags[1])["io_signals"] = "AI; DIAG:SL"
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "i.csv")
        t.write_csv(p, t.INDEX_COLS, ix)
        r = t.convert(COL, p, hardware=ia.load_hardware())
    typ = Counter(s["signal_type"] for s in r["io"])
    assert typ["RTD"] == 1 and typ["SL"] == 1 and {"RTD", "SL"} <= {s["signal_type"] for s in r["summary"]}
    placed = {x["io_tag"]: x["card_type"] for x in r["assignment"]["register"]}
    assert placed[tags[0]] == "RTD" and tags[1] + "-DIAG" not in placed, "a serial signal takes no channel"
    assert not [f for f in r["findings"] if f["check"] == "C10" and "DIAG" in f["item"]]


def test_interlock_column():
    r = t.convert([FLARE], cause_effect=True)
    part = {x["effect"] for x in r["cause_effect"]["relations"] if x["logic"] == "I-0104"}
    got = {x["tag"] for x in r["index"] if "I-0104" in x["interlock"]}
    assert part and part <= got
    trip = [s for s in r["io"] if s["io_tag"].endswith("-TRIP")]
    assert all("I-0104" in s["interlock"] for s in trip)
    assert all("I-0104" not in s["interlock"] for s in r["io"] if s["io_tag"].endswith(("-RUN", "-FLT", "-START", "-STOP")))


def found(rows, check):
    io = t.build_io(rows, t.load_config())[0]
    return [f for f in t.run_checks(rows, io, [], [], t.load_config()) if f["check"] == check]


def test_contact_and_fail_position_are_two_things():
    _, a = one(io_signals="RUN:DI; FLT:DI; START:DO", instrument_type="Motor (MCC interface)", contact="RUN:NO; FLT:NC")
    assert [s["contact"] for s in a] == ["NO", "NC", ""]
    _, a = one(io_signals="DO; ZSO:DI", instrument_type="Shutdown valve", fail_position="FC", contact="ZSO:NO")
    assert [(s["fail_position"], s["contact"]) for s in a] == [("FC", ""), ("", "NO")]
    with tempfile.TemporaryDirectory() as d:                 # an index of v1.6 has one column for both
        p = os.path.join(d, "old.csv")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("tag,loop_number,io_signals,fail_or_normal_state\nPSH-1,1,DI,NC\nFV-2,2,AO,FC\n")
        a, b = t.read_table(p)
    assert (a["contact"], a["fail_position"], b["contact"], b["fail_position"]) == ("NC", "", "", "FC")


def test_c30_broken_wire_on_a_trip_switch():
    kw = dict(io_signals="DI", instrument_type="Pressure switch", measured_variable="P")
    c30 = lambda fn, c, lock="I-1@SIS": bool(found([one(function=fn, contact=c, interlock=lock, **kw)[0]], "C30"))
    assert [c30("SHH", "NC"), c30("SHH", "NO"), c30("SLL", "NO"), c30("SLL", "NC")] == [False, True, False, True]
    assert not c30("SHH", ""), "open is not wrong"
    assert not c30("SH", "NO", ""), "an alarm only"


def test_c31_bus_segments():
    dev = lambda n, seg: dict(one(io_signals="SL", instrument_type="Flow transmitter", segment=seg)[0], tag=f"FT-{n}")
    assert found([dev(1, "")], "C31")[0]["severity"] == "Warning"
    assert found([dev(i, "FF-01") for i in range(32)], "C31")[0]["severity"] == "Info"
    assert found([dev(i, "FF-01") for i in range(33)], "C31")[0]["severity"] == "Error"


def test_c32_emergency_stop():
    def edit(to):
        def f(m):
            x = node(m, "LT-0111")
            x.update(tag="EPB-0900", func="EPB", loop="0900")
            ends = {node(m, "UY-0101")["id"], node(m, "I-0104")["id"]}
            m["signals"] = [s for s in m["signals"] if x["id"] not in (s["a"], s["b"])] + [
                {"a": x["id"], "b": node(m, to)["id"], "kind": "electric"}]
            assert ends
        return f
    r = changed(edit("UY-0101"))
    assert hits(r, "C32", "EPB-0900") and io(r, "EPB-0900") == [("EPB-0900", "DI", "BPCS")]
    assert not hits(changed(edit("I-0104")), "C32", "EPB-0900"), "a safety system may take it"


def test_position_transmitter_and_pulse():
    def edit(m):
        node(m, "LT-0111").update(tag="ZT-0110", func="ZT", loop="0110")
    r = changed(edit)
    assert io(r, "ZT-0110")[0][1] == "AI"
    assert {x[1] for x in io(r, "SDV-0110")} == {"DO", "DI"}, "the limit switches stay"
    _, a = one(io_signals="PULSE", instrument_type="Turbine meter", measured_variable="F")
    assert (a[0]["signal_type"], a[0]["direction"], a[0]["range_max"]) == ("PULSE", "Input", "TBD")


def test_reversing_motor():
    _, a = one(io_signals="FWD:DO; REV:DO; STOP:DO; RUNF:DI; RUNR:DI", instrument_type="Motor (MCC interface)")
    assert [s["signal_description"] for s in a] == ["Start forward", "Start reverse", "Stop command", "Running forward", "Running reverse"]


def test_signals_of_one_motor_stay_on_one_card():
    at = defaultdict(set)
    for x in assigned()["assignment"]["register"]:
        if x["io_tag"].endswith(("-RUN", "-FLT", "-START", "-STOP")):
            at[(x["io_tag"].rsplit("-", 1)[0], x["card_type"])].add((x["cabinet"], x["rack"], x["slot"]))
    assert at and all(len(v) == 1 for v in at.values())
    assert not at[("P-101A", "DI")] & at[("P-101B", "DI")], "duty and standby pump apart"


if __name__ == "__main__":
    fs = [(k, v) for k, v in list(globals().items()) if k.startswith("test_")]
    bad = 0
    for k, f in fs:
        try:
            f()
            print("ok   ", k)
        except (Exception, SystemExit) as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", k, type(e).__name__, e)
    print(f"{len(fs) - bad}/{len(fs)} passed")
    sys.exit(bool(bad))
