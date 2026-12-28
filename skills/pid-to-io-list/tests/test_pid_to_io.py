"""python3 tests/test_pid_to_io.py   (or: python3 -m pytest tests)"""
import copy
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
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
    assert row(r, "FV-0101")["fail_or_normal_state"] == "FC"             # the data sheet says fail open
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
    assert d.same("range_units", "\u00b0C", "degC") and d.same("fail_or_normal_state", "Fail closed", "FC")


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


if __name__ == "__main__":
    fs = [(k, v) for k, v in list(globals().items()) if k.startswith("test_")]
    bad = 0
    for k, f in fs:
        try:
            f()
            print("ok   ", k)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print("FAIL ", k, type(e).__name__, e)
    print(f"{len(fs) - bad}/{len(fs)} passed")
    sys.exit(bool(bad))
