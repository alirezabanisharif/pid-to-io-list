# Check report

pid_to_io.py 1.6.1. 7 index rows, 6 I/O signals: **1 errors, 5 warnings**.

## Checks

| Check | What | Errors | Warnings | Basis |
|---|---|---|---|---|
| C1 | Every instrument has a loop number | 0 | 0 | ANSI/ISA-5.1-2009 A.2.2, A.4 |
| C2 | Every tag is unique | 1 | 0 | ANSI/ISA-5.1-2009 A.3.2 |
| C3 | Minimum index fields are filled or marked TBD | 0 | 5 | ANSI/ISA-5.1-2009 A.2.2 |
| C4 | SIS devices and logic not shared with the BPCS without a recorded justification | 0 | 0 | IEC 61511-1:2003 11.2.4, 11.2.10 (superseded by edition 2, 2016) |
| C5 | SIL from HAZOP/LOPA recorded for every SIS instrument | 0 | 0 | IEC 61511-1:2003 9.2.2, 10.3.1 |
| C6 | IS and non-IS signals counted separately | 0 | 0 | IEC 60079-11 6.2.1 (terminals); installation rules are in IEC 60079-14 |
| C7 | Spare capacity per system and signal type | 0 | 0 | API RP 554:1995 2.4.5.9 (PLC), 2.5.2.9.1 (DCS); project specification overrides |
| C8 | Every alarm set point has a priority and class | 0 | 0 | ANSI/ISA-18.2-2016 9.2.1 |
| C9 | Data sheets and index agree | 0 | 0 | Project; data sheet forms per ISA-20-1981, ISA-TR20.00.01 |
| C30 | A trip switch opens its circuit at the trip | 0 | 0 | Good practice: Kuphaldt, Electric Circuits IV, 6.5 |
| C31 | Bus devices have a segment and the segment is not overloaded | 0 | 0 | Project; 32 per segment: SAMSON L454EN |
| C32 | An emergency stop does not depend on the control system | 0 | 0 | Good practice: Bryan, Programmable Controllers, ch. 11 and 20 |

## Findings

| Severity | Check | Item | Finding |
|---|---|---|---|
| Error | C2 | PI-0203 | 2 rows with this tag in the index |
| Warning | C3 | LT-0201 | blank: datasheet_no, installation_detail_no, location_plan_no, range_min, range_max, range_units |
| Warning | C3 | LV-0201 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0203 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0203 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PSV-0201 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Info | C6 | all | IS 0, non-IS 4, TBD 2 (TBD: protection_concept is blank) |
| Info | C7 | BPCS AI | 1 used + 1 spare = 2 |
| Info | C7 | BPCS AO | 1 used + 1 spare = 2 |
| Info | C7 | BPCS DI | 2 used + 1 spare = 3 |
| Info | C7 | BPCS DO | 2 used + 1 spare = 3 |
| Info | IO | DI | 2 of 2 digital inputs without NO or NC: it comes from the data sheets and the MCC interface |

## I/O count

| System | Type | IS / non-IS | Used | Spare | Total |
|---|---|---|---|---|---|
| BPCS | AI | TBD | 1 | 1 | 2 |
| BPCS | AO | TBD | 1 | 1 | 2 |
| BPCS | DI | non-IS | 2 | 1 | 3 |
| BPCS | DO | non-IS | 2 | 1 | 3 |

Spare = used signals x spare percentage (default 20 %), rounded up per row. Spare cabinet space is not included.

Preliminary engineering data. SIL, area classification and set points are inputs, and the lists need the review of the responsible I&C engineer.
