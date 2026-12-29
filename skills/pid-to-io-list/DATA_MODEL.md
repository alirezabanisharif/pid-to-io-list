# Instrument Index and I/O List: data model (v1.2)

Scope of v1: **P&ID (JSON) → Instrument Index → I/O List**, with Excel/CSV export and I/O counts by signal type and system.
I/O assignment and cabinet sizing: `IO_ASSIGNMENT.md`. Cause and effect matrix: `CAUSE_EFFECT.md`. Loop diagrams: `LOOP_DIAGRAMS.md`. Cables and wiring: `CABLES.md`. Later: C&E and SIF list (v3).

Rules below are written in our own words with the clause they come from. Do not copy standard text or tables into this repo.

---

## 1. Principle: one source of truth

- The Instrument Index is the master record. The I/O List is **derived** from it and never edited on its own.
  *Basis: Meier & Meier, Instrumentation and Control Systems Documentation (2011), Ch. 3: enter data once; the index is the master record of tag numbers and functions.*
- The Index is filled from the P&ID Generator JSON, so a tag typed on the P&ID is never typed again.

## 2. Instrument Index: one row per instrument

| Column | Meaning | Source / rule |
|---|---|---|
| `tag` | Full tag, e.g. FT-101 | ISA-5.1-2009 A.2.2 (minimum content of an index) |
| `loop_number` | Loop number, e.g. 101 | ISA-5.1 (minimum content). **Missing = error** |
| `measured_variable` | First letter (F, T, P, L, A...) | ISA-5.1 identification letters |
| `function` | Succeeding letters (T, IC, V, SHH...) | ISA-5.1 |
| `service_description` | What it measures or does | ISA-5.1 (minimum content) |
| `instrument_type` | e.g. DP transmitter, globe control valve | Project |
| `pid_drawing` | P&ID number | ISA-5.1 (minimum content) |
| `line_or_equipment` | Line number or equipment tag it sits on | P&ID JSON |
| `location` | Field / local panel / main panel / DCS / SIS | ISA-5.1 bubble location |
| `datasheet_no` | Specification form number | ISA-5.1 (minimum content); forms per ISA-20 |
| `installation_detail_no` | Hook-up / install detail | ISA-5.1 (minimum content) |
| `location_plan_no` | Location plan drawing | ISA-5.1 (minimum content) |
| `range_min`, `range_max`, `range_units` | Calibrated range | Datasheet |
| `alarm_LL`, `alarm_L`, `alarm_H`, `alarm_HH` | Alarm and trip set points | ISA-18.2 (alarms must be rationalized and recorded) |
| `system` | BPCS / SIS / F&G / Package | Control philosophy |
| `sif_id` | Safety function it belongs to | IEC 61511 SIF list |
| `sil_from_lopa` | SIL **as given by the HAZOP/LOPA team** | IEC 61511. **Input only, never computed by the tool** |
| `hazardous_area` | Zone, gas group, temperature class | Area classification (IEC 60079-10-1) |
| `protection_concept` | Ex ia, Ex ib, Ex d... | IEC 60079-11 (intrinsic safety) |
| `status`, `revision` | IFD / IFC / As-built, revision | Document control |
| `io_signals` | Physical signals of this device, e.g. `AI`, `DO; ZSO:DI; ZSC:DI`, `TRIP:DO@SIS` | Drafted from the default mapping, editable |
| `signal_spec` | Signal of this device; blank = project default per signal type | Data sheet |
| `fail_or_normal_state` | FC / FO / FL from the P&ID; normal state of the output | P&ID JSON, then project |
| `redundancy` | Voting, 1oo1, 1oo2, 2oo3 | Safety requirements specification |
| `alarm_priority`, `alarm_class` | One value for all limits, or per limit: `H:2; HH:1` | ISA-18.2, clause 9.2.1 |
| `also_used_by` | The other system that uses this device or function (SIS / BPCS) | Derived from the P&ID signals, check C4 |
| `sharing_justification` | Why the sharing is acceptable, with the document number | IEC 61511-1:2003 §11.2.4, §11.2.10 |
| `remarks` | Free text | Project |

**Why the last nine columns (new since v1.1).** The I/O List is computed from the index alone. In the first
draft it had columns (voting, alarm priority, normal state) with no source in the index, so they could
only have been typed into the I/O List, against section 1. They now live in the index.

**Who owns a column.** Loop, letters, P&ID number, line or equipment, location, status, revision and
`also_used_by` follow the P&ID on every run. `system`, `io_signals`, `instrument_type`, `service_description`,
`fail_or_normal_state` and `redundancy` are drafted by the tool and kept once they hold a value in the index
that is given back. Everything else belongs to the engineer.

**What gets a row.** Field devices, valves, relief valves, motors (as MCC interface, exempt from C1) and shared
functions (DCS / PLC / SIS bubbles). A shared function has no wiring, so it gets no I/O.

## 3. I/O List: one row per signal

| Column | Meaning |
|---|---|
| `io_tag` | Signal tag. Same as instrument tag, or with suffix for multiple signals (XV-201-ZSO) |
| `instrument_tag`, `loop_number` | Link back to the Index |
| `service_description`, `pid_drawing` | Copied from the Index |
| `from`, `to` | Field, local panel, main panel or MCC, and the system; turned round for outputs |
| `signal_type` | AI / AO / DI / DO (later: RTD, TC, pulse, fieldbus) |
| `signal_spec` | 4-20 mA HART, 24 VDC, dry contact... |
| `direction` | Input / Output |
| `system` | BPCS / SIS / F&G. Inherited from the Index |
| `is_circuit` | IS / non-IS |
| `fail_or_normal_state` | NO/NC for contacts; energized or de-energized in normal operation |
| `redundancy` | 1oo1, 1oo2, 2oo3 (SIS) |
| `range_min`, `range_max`, `range_units`, `alarm_LL` to `alarm_HH` | Copied from the Index, on the main input signal only |
| `alarm_priority`, `alarm_class` | From the alarm rationalization (ISA-18.2) |
| `cabinet`, `rack`, `slot`, `channel` | Filled by the I/O assignment (`--assign`), else empty |
| `cable_no` | Field cable from the loop data (`--loops`), else empty |

### Default signal mapping from the tag (editable per project)

| Instrument | I/O generated |
|---|---|
| Transmitter (xT: FT, PT, TT, LT, AT) | 1 × AI |
| Control valve (xV in a control loop) | 1 × AO, plus DI for limit switches if specified |
| Switch (xS, xSH, xSL, xSHH, xSLL), **field or panel device** | 1 × DI |
| The same letters in a DCS / PLC / SIS bubble | **No I/O**: a software limit on a transmitter that already has its AI |
| On/off or shutdown valve (XV, xSV) | 1 × DO (solenoid) + 2 × DI (ZSO, ZSC) |
| Solenoid valve with its own tag | 1 × DO; the valve it drives then gets no DO of its own |
| Position switch with its own tag on a valve | 1 × DI; the valve then gets no ZSO / ZSC of its own |
| Motor (pump, fan) via MCC | DI run status, DI fault, DO start, DO stop (per electrical interface spec), plus a separate SIS trip DO when an SIS function acts on the motor |
| Run or fault contact drawn with its own tag (YS, XS) | 1 × DI; the motor then loses the default RUN / FLT |
| Speed control station (SC, SIC) on a motor | 1 × AO; a DCS or PLC speed function adds SPEED (AO) to the motor |
| Motor and local switch without a control system on the drawing | **No I/O**: hard-wired |
| Signal diamond without a number (interconnect) | **No row**: a junction, the signals run through it. Reported as a warning |
| I/P converter with its own tag (PY, FY) before a control valve | 1 × AO; the valve then gets no AO of its own |
| Output contact to the starter with its own tag (MXS, XSD) | 1 × DO; the motor then loses the default TRIP |
| Lamp or horn on a panel, driven by the system (UA, XA, XL) | 1 × DO |
| Indicator only (PI, TI gauges) | **No I/O**: local instrument |

### System (BPCS or SIS)

Taken from the P&ID: the first shared function the signal reaches (transmitters, switches) or comes from
(valves). An SIS bubble gives SIS, a DCS or PLC bubble gives BPCS. No signal drawn: the system stays blank and is
reported.

## 4. Checks (v1)

| ID | Check | Severity | Basis |
|---|---|---|---|
| C1 | Every instrument has a loop number | Error | ISA-5.1 (this is the v1.2.0 P&ID Generator lesson) |
| C2 | Every tag is unique | Error | ISA-5.1 |
| C3 | Every ISA-5.1 minimum index field is filled (or marked TBD) | Warning | ISA-5.1 |
| C4 | An SIS device is not used for BPCS control, and no BPCS function sits in an SIS trip path, unless a justification is recorded | Error | IEC 61511-1:2003 §11.2.4 (BPCS separate and independent unless qualified) and §11.2.10 (devices shared with process control). *Edition 2 (2016) replaces the 2003 edition: confirm the clauses there.* |
| C5 | `sil_from_lopa` is present for every SIS instrument, and the tool never fills it | Error if missing | IEC 61511-1:2003 §9.2.2, §10.3.1 (SIL comes from the risk reduction needed) |
| C6 | IS and non-IS signals are counted and listed separately; a blank protection concept counts as TBD, never as non-IS | Info | IEC 60079-11 §6.2.1 covers separation at the terminals of the apparatus. Separation of cables and cabinets is an installation matter: IEC 60079-14 (not in the library yet). |
| C7 | Spare capacity shown per system and signal type | Info | API RP 554 (1995) §2.4.5.9 (PLC): at least 20% spare capacity plus 20% spare space; §2.5.2.9.1 (DCS): design for point count + 30%, at least 10% installed spare. *Project or company specs override; the 1995 edition is superseded: check API RP 554 Part 2, 2nd ed. (2023).* The tool uses 20% of the used signals, rounded up, set in `scripts/config/default.json`. |
| C8 | Every alarm set point has a priority and class | Warning | ANSI/ISA-18.2-2016 §9.2.1 (documented for every rationalized alarm) |

| C9 | Data sheets and index agree. A fail position that differs is an error, other values a warning | Error / Warning | Project. Data sheet forms per ISA-20-1981 and ISA-TR20.00.01 |

Data sheets fill blank and TBD fields only and never overwrite the index: see [DATASHEETS.md](DATASHEETS.md). The SIL a device is certified for is logged, not used.

## 5. Outputs (v1)

1. `instrument_index.xlsx`: one row per instrument, with cover, open items and legend
2. `io_list.xlsx`: one row per signal, with cover and I/O summary
3. `io_summary`: counts by system × signal type × IS/non-IS, with spares added
4. `check_report`: C1 to C9 findings

## 6. Not in v1, and never automatic

- **SIL determination**: risk assessment (HAZOP/LOPA). The tool only records it.
- **Hazardous area classification**: an input from the area classification study.
- **Final I/O assignment and cabinet layout**: `--assign` gives a preliminary one, to be reviewed by the I&C engineer and the system vendor.
- **Cable sizing and routing**: lengths and sizes in the cable schedule are inputs.

## Reference library used

ANSI/ISA-5.1-2009 (a 2022 edition exists) · ISA-20-1981 · ANSI/ISA-18.2-2016 · IEC 61511-1:2003 · IEC 60079-11 · API RP 554 (1995) · Meier & Meier (2011).
Later: ISO 5167 (flow element datasheets), API RP 555 (analyzers), ANSI/ISA-5.4 (loop diagrams), ANSI/ISA-5.2 (logic).
