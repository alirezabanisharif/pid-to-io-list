# Check report

pid_to_io.py 1.6.2. 42 index rows, 35 I/O signals: **7 errors, 37 warnings**.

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
| C9 | Data sheets and index agree | 1 | 0 | Project; data sheet forms per ISA-20-1981, ISA-TR20.00.01 |
| C30 | A trip switch opens its circuit at the trip | 0 | 0 | Good practice: Kuphaldt, Electric Circuits IV, 6.5 |
| C31 | Bus devices have a segment and the segment is not overloaded | 0 | 0 | Project; 32 per segment: SAMSON L454EN |
| C32 | An emergency stop does not depend on the control system | 0 | 0 | Good practice: Bryan, Programmable Controllers, ch. 11 and 20 |

## Findings

| Severity | Check | Item | Finding |
|---|---|---|---|
| Error | C5 | LT-0105 | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | LT-0204 | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | P-101A | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | P-101B | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | P-102A | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | P-102B | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C9 | FV-0101 | fail_position is 'FC' in the index and 'FO' on the data sheet: index kept [sample-datasheets.pdf, p. 5] |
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
| Info | C6 | all | IS 5, non-IS 20, TBD 10 (TBD: protection_concept is blank) |
| Info | C7 | BPCS AI | 7 used + 2 spare = 9 |
| Info | C7 | BPCS AO | 6 used + 2 spare = 8 |
| Info | C7 | BPCS DI | 8 used + 2 spare = 10 |
| Info | C7 | BPCS DO | 8 used + 2 spare = 10 |
| Info | C7 | SIS AI | 2 used + 2 spare = 4 |
| Info | C7 | SIS DO | 4 used + 1 spare = 5 |
| Info | IO | DI | 8 of 8 digital inputs without NO or NC: it comes from the data sheets and the MCC interface |

## Notes from reading the P&ID and the index

| Severity | Item | Note |
|---|---|---|
| Info | FT-0101 | flow element on the line has no tag of its own on the P&ID; add its index row by hand (data sheet per ISO 5167 or the maker) |
| Info | FT-0202 | flow element on the line has no tag of its own on the P&ID; add its index row by hand (data sheet per ISO 5167 or the maker) |

## Values taken from data sheets

| Tag | Field | Value | Action | Source |
|---|---|---|---|---|
| FT-0101 | instrument_type | Differential pressure flow transmitter | filled | sample-datasheets.pdf, p. 1 |
| FT-0101 | signal_spec | 4-20 mA HART | filled | sample-datasheets.pdf, p. 1 |
| FT-0101 | hazardous_area | Zone 2 IIA T3 | filled | sample-datasheets.pdf, p. 1 |
| FT-0101 | protection_concept | Ex ia | filled | sample-datasheets.pdf, p. 1 |
| FT-0101 | datasheet_no | DS-FT-0101 | filled | sample-datasheets.pdf, p. 1 |
| FT-0101 | range_min | 0 | filled | sample-datasheets.pdf, p. 1 |
| FT-0101 | range_max | 12000 | filled | sample-datasheets.pdf, p. 1 |
| FT-0101 | range_units | kg/h | filled | sample-datasheets.pdf, p. 1 |
| TT-0102 | instrument_type | Head-mounted temperature transmitter, Pt100 | filled | sample-datasheets.pdf, p. 2 |
| TT-0102 | signal_spec | 4-20 mA HART | filled | sample-datasheets.pdf, p. 2 |
| TT-0102 | hazardous_area | Zone 2 IIA T3 | filled | sample-datasheets.pdf, p. 2 |
| TT-0102 | protection_concept | Ex ia | filled | sample-datasheets.pdf, p. 2 |
| TT-0102 | datasheet_no | DS-TT-0102 | filled | sample-datasheets.pdf, p. 2 |
| TT-0102 | range_min | 0 | filled | sample-datasheets.pdf, p. 2 |
| TT-0102 | range_max | 150 | filled | sample-datasheets.pdf, p. 2 |
| TT-0102 | range_units | °C | filled | sample-datasheets.pdf, p. 2 |
| PT-0103 | instrument_type | Gauge pressure transmitter | filled | sample-datasheets.pdf, p. 3 |
| PT-0103 | signal_spec | 4-20 mA HART | filled | sample-datasheets.pdf, p. 3 |
| PT-0103 | hazardous_area | Zone 2 IIA T3 | filled | sample-datasheets.pdf, p. 3 |
| PT-0103 | protection_concept | Ex ia | filled | sample-datasheets.pdf, p. 3 |
| PT-0103 | datasheet_no | DS-PT-0103 | filled | sample-datasheets.pdf, p. 3 |
| PT-0103 | range_min | 0 | filled | sample-datasheets.pdf, p. 3 |
| PT-0103 | range_max | 4 | filled | sample-datasheets.pdf, p. 3 |
| PT-0103 | range_units | barg | filled | sample-datasheets.pdf, p. 3 |
| LT-0105 | instrument_type | Guided wave radar level transmitter | filled | sample-datasheets.pdf, p. 4 |
| LT-0105 | signal_spec | 4-20 mA HART | filled | sample-datasheets.pdf, p. 4 |
| LT-0105 | hazardous_area | Zone 2 IIA T3 | filled | sample-datasheets.pdf, p. 4 |
| LT-0105 | protection_concept | Ex ia | filled | sample-datasheets.pdf, p. 4 |
| LT-0105 | datasheet_no | DS-LT-0105 | filled | sample-datasheets.pdf, p. 4 |
| LT-0105 | range_min | 0 | filled | sample-datasheets.pdf, p. 4 |
| LT-0105 | range_max | 1800 | filled | sample-datasheets.pdf, p. 4 |
| LT-0105 | range_units | mm | filled | sample-datasheets.pdf, p. 4 |
| LT-0105 | sil_capability | SIL 2 capable (IEC 61508) | logged only: certified capability of the device, not the SIL required by the LOPA | sample-datasheets.pdf, p. 4 |
| FV-0101 | instrument_type | Globe control valve with smart positioner | filled | sample-datasheets.pdf, p. 5 |
| FV-0101 | signal_spec | 4-20 mA HART | filled | sample-datasheets.pdf, p. 5 |
| FV-0101 | hazardous_area | Zone 2 IIA T3 | filled | sample-datasheets.pdf, p. 5 |
| FV-0101 | protection_concept | Ex ia | filled | sample-datasheets.pdf, p. 5 |
| FV-0101 | datasheet_no | DS-FV-0101 | filled | sample-datasheets.pdf, p. 5 |

## I/O count

| System | Type | IS / non-IS | Used | Spare | Total |
|---|---|---|---|---|---|
| BPCS | AI | IS | 3 | 1 | 4 |
| BPCS | AI | TBD | 4 | 1 | 5 |
| BPCS | AO | IS | 1 | 1 | 2 |
| BPCS | AO | TBD | 5 | 1 | 6 |
| BPCS | DI | non-IS | 8 | 2 | 10 |
| BPCS | DO | non-IS | 8 | 2 | 10 |
| SIS | AI | IS | 1 | 1 | 2 |
| SIS | AI | TBD | 1 | 1 | 2 |
| SIS | DO | non-IS | 4 | 1 | 5 |

Spare = used signals x spare percentage (default 20 %), rounded up per row. Spare cabinet space is not included.

Preliminary engineering data. SIL, area classification and set points are inputs, and the lists need the review of the responsible I&C engineer.
