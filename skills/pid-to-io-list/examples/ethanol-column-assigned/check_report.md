# Check report

pid_to_io.py 1.6.2. 42 index rows, 35 I/O signals: **6 errors, 48 warnings**.

## Checks

| Check | What | Errors | Warnings | Basis |
|---|---|---|---|---|
| C1 | Every instrument has a loop number | 0 | 0 | ANSI/ISA-5.1-2009 A.2.2, A.4 |
| C2 | Every tag is unique | 0 | 0 | ANSI/ISA-5.1-2009 A.3.2 |
| C3 | Minimum index fields are filled or marked TBD | 0 | 27 | ANSI/ISA-5.1-2009 A.2.2 |
| C4 | SIS devices and logic not shared with the BPCS without a recorded justification | 0 | 0 | IEC 61511-1:2003 11.2.4, 11.2.10 (superseded by edition 2, 2016) |
| C5 | SIL from HAZOP/LOPA recorded for every SIS instrument | 6 | 6 | IEC 61511-1:2003 9.2.2, 10.3.1 |
| C6 | IS and non-IS signals counted separately | 0 | 0 | IEC 60079-11 6.2.1 (terminals); installation rules are in IEC 60079-14 |
| C7 | Spare capacity per system and signal type | 0 | 0 | API RP 554:1995 2.4.5.9 (PLC), 2.5.2.9.1 (DCS); project specification overrides |
| C8 | Every alarm set point has a priority and class | 0 | 4 | ANSI/ISA-18.2-2016 9.2.1 |
| C9 | Data sheets and index agree | 0 | 0 | Project; data sheet forms per ISA-20-1981, ISA-TR20.00.01 |
| C30 | A trip switch opens its circuit at the trip | 0 | 0 | Good practice: Kuphaldt, Electric Circuits IV, 6.5 |
| C31 | Bus devices have a segment and the segment is not overloaded | 0 | 0 | Project; 32 per segment: SAMSON L454EN |
| C32 | An emergency stop does not depend on the control system | 0 | 0 | Good practice: Bryan, Programmable Controllers, ch. 11 and 20 |
| C10 | Every I/O signal has one channel | 0 | 0 | Project |
| C11 | One system per rack; IS and non-IS on separate cards | 0 | 0 | IEC 61511-1:2003 11.2.4; IEC 60079-11 6.2.1 for the terminals |
| C12 | Redundant and spare devices are not on one card | 0 | 0 | Common-mode failure of the input card: Instrument Engineers' Handbook (Liptak); IEC 61511-1:2003 9.5 |
| C13 | Installed spare channels and spare slots | 0 | 0 | API RP 554:1995 2.4.5.9; project specification overrides |
| C14 | No card is planned for signals with an open protection concept | 0 | 0 | Project |
| C15 | Every interlock has a cause, an effect and the I/O signals for both | 0 | 0 | ISA-5.1-2009 for the tags; project |
| C16 | Every relation has an action, and a valve trips to its fail position | 0 | 0 | Project |
| C17 | Voting and reset are filled in for the SIS; cause and effect name the same SIF | 0 | 2 | IEC 61511-1:2003 clause 10 (safety requirements specification) |
| C18 | The matrix and the P&ID hold the same relations | 0 | 0 | Project |
| C19 | Loop diagram: minimum content filled in | 0 | 9 | ISA-5.4-1991 5.2 |
| C20 | Loop data and I/O List hold the same signals and channels | 0 | 0 | Project |
| C21 | A terminal and a pair are used once; IS and non-IS apart | 0 | 0 | Project; for IS and non-IS see IEC 60079-14 (text not consulted) |

## Findings

| Severity | Check | Item | Finding |
|---|---|---|---|
| Error | C5 | LT-0105 | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | LT-0204 | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | P-101A | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | P-101B | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | P-102A | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | P-102B | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Warning | C3 | FT-0101 | blank: installation_detail_no, location_plan_no |
| Warning | C3 | FT-0202 | blank: datasheet_no, installation_detail_no, location_plan_no, range_min, range_max, range_units |
| Warning | C3 | FV-0101 | blank: installation_detail_no, location_plan_no |
| Warning | C3 | FV-0202 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | LG-0104 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | LG-0203 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | LT-0104 | blank: datasheet_no, installation_detail_no, location_plan_no, range_min, range_max, range_units |
| Warning | C3 | LT-0105 | blank: installation_detail_no, location_plan_no |
| Warning | C3 | LT-0203 | blank: datasheet_no, installation_detail_no, location_plan_no, range_min, range_max, range_units |
| Warning | C3 | LT-0204 | blank: datasheet_no, installation_detail_no, location_plan_no, range_min, range_max, range_units |
| Warning | C3 | LV-0104 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | LV-0203 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0112A | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0112B | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0113A | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0113B | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0207A | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0207B | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0208A | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0208B | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PSV-0107 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PT-0103 | blank: installation_detail_no, location_plan_no |
| Warning | C3 | PT-0201 | blank: datasheet_no, installation_detail_no, location_plan_no, range_min, range_max, range_units |
| Warning | C3 | PV-0201 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | TI-0206 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | TT-0102 | blank: installation_detail_no, location_plan_no |
| Warning | C3 | TV-0102 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C5 | LT-0105 | sif_id missing: which safety function does it belong to? |
| Warning | C5 | LT-0204 | sif_id missing: which safety function does it belong to? |
| Warning | C5 | P-101A | sif_id missing: which safety function does it belong to? |
| Warning | C5 | P-101B | sif_id missing: which safety function does it belong to? |
| Warning | C5 | P-102A | sif_id missing: which safety function does it belong to? |
| Warning | C5 | P-102B | sif_id missing: which safety function does it belong to? |
| Warning | C8 | LT-0104 | alarm/trip limit: no value for L, H; no priority for L, H; no class for L, H |
| Warning | C8 | LT-0105 | alarm/trip limit: no value for LL; no priority for LL; no class for LL |
| Warning | C8 | LT-0203 | alarm/trip limit: no value for L, H; no priority for L, H; no class for L, H |
| Warning | C8 | LT-0204 | alarm/trip limit: no value for LL; no priority for LL; no class for LL |
| Warning | C17 | I-0106 | open: voting (redundancy in the index), reset |
| Warning | C17 | I-0205 | open: voting (redundancy in the index), reset |
| Warning | C19 | F-0202 | open: controller action (DIR or REV) |
| Warning | C19 | L-0104 | open: controller action (DIR or REV) |
| Warning | C19 | L-0203 | open: controller action (DIR or REV) |
| Warning | C19 | P-0201 | open: controller action (DIR or REV) |
| Warning | C19 | P-101A | open: terminals at the device, field cable, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours |
| Warning | C19 | P-101B | open: terminals at the device, field cable, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours |
| Warning | C19 | P-102A | open: terminals at the device, field cable, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours |
| Warning | C19 | P-102B | open: terminals at the device, field cable, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours |
| Warning | C19 | T-0102 | open: controller action (DIR or REV) |
| Info | IO | DI | 8 of 8 digital inputs without NO or NC: it comes from the data sheets and the MCC interface |
| Info | C6 | all | IS 15, non-IS 20, TBD 0 (TBD: protection_concept is blank) |
| Info | C7 | BPCS AI | 7 used + 2 spare = 9 |
| Info | C7 | BPCS AO | 6 used + 2 spare = 8 |
| Info | C7 | BPCS DI | 8 used + 2 spare = 10 |
| Info | C7 | BPCS DO | 8 used + 2 spare = 10 |
| Info | C7 | SIS AI | 2 used + 1 spare = 3 |
| Info | C7 | SIS DO | 4 used + 1 spare = 5 |
| Info | C13 | BPCS AI IS | 2 card(s), 7 used + 9 spare of 16 channels |
| Info | C13 | BPCS AO IS | 1 card(s), 6 used + 2 spare of 8 channels |
| Info | C13 | BPCS DI non-IS | 2 card(s), 8 used + 24 spare of 32 channels |
| Info | C13 | BPCS DO non-IS | 2 card(s), 8 used + 24 spare of 32 channels |
| Info | C13 | BPCS slots | 7 used + 9 spare of 16 |
| Info | C13 | SIS AI IS | 1 card(s), 2 used + 6 spare of 8 channels |
| Info | C13 | SIS DO non-IS | 2 card(s), 4 used + 28 spare of 32 channels |
| Info | C13 | SIS slots | 3 used + 5 spare of 8 |

## Notes from reading the P&ID and the index

| Severity | Item | Note |
|---|---|---|
| Info | FT-0101 | flow element on the line has no tag of its own on the P&ID; add its index row by hand (data sheet per ISO 5167 or the maker) |
| Info | FT-0202 | flow element on the line has no tag of its own on the P&ID; add its index row by hand (data sheet per ISO 5167 or the maker) |

## I/O count

| System | Type | IS / non-IS | Used | Spare | Total |
|---|---|---|---|---|---|
| BPCS | AI | IS | 7 | 2 | 9 |
| BPCS | AO | IS | 6 | 2 | 8 |
| BPCS | DI | non-IS | 8 | 2 | 10 |
| BPCS | DO | non-IS | 8 | 2 | 10 |
| SIS | AI | IS | 2 | 1 | 3 |
| SIS | DO | non-IS | 4 | 1 | 5 |

Spare = used signals x spare percentage (default 20 %), rounded up per row. Spare cabinet space is not included.

## I/O assignment

Hardware: Generic hardware, not a vendor product: replace with the values of the selected system.

| System | Signals | Channels | Cards | Racks | I/O cabinets | Terminals | Marshalling cabinets |
|---|---|---|---|---|---|---|---|
| BPCS | 29 | 88 | 7 | 2 | 1 | 176 | 1 |
| SIS | 6 | 40 | 3 | 1 | 1 | 80 | 1 |

## Cause and effect

| Interlock | System | Cause | Limit | Effect | Action |
|---|---|---|---|---|---|
| I-0106 | SIS | LSLL-0105 | LL | P-102A | OFF |
| I-0106 | SIS | LSLL-0105 | LL | P-102B | OFF |
| I-0205 | SIS | LSLL-0204 | LL | P-101A | OFF |
| I-0205 | SIS | LSLL-0204 | LL | P-101B | OFF |

Preliminary engineering data. SIL, area classification and set points are inputs, and the lists need the review of the responsible I&C engineer.
