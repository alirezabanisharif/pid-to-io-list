# Check report

pid_to_io.py 1.7.0. 18 index rows, 17 I/O signals: **4 errors, 38 warnings**.

## Checks

| Check | What | Errors | Warnings | Basis |
|---|---|---|---|---|
| C1 | Every instrument has a loop number | 0 | 0 | ANSI/ISA-5.1-2009 A.2.2, A.4 |
| C2 | Every tag is unique | 0 | 0 | ANSI/ISA-5.1-2009 A.3.2 |
| C3 | Minimum index fields are filled or marked TBD | 0 | 10 | ANSI/ISA-5.1-2009 A.2.2 |
| C4 | SIS devices and logic not shared with the BPCS without a recorded justification | 0 | 0 | IEC 61511-1:2003 11.2.4, 11.2.10 (superseded by edition 2, 2016) |
| C5 | SIL from HAZOP/LOPA recorded for every SIS instrument | 4 | 4 | IEC 61511-1:2003 9.2.2, 10.3.1 |
| C6 | IS and non-IS signals counted separately | 0 | 0 | IEC 60079-11 6.2.1 (terminals); installation rules are in IEC 60079-14 |
| C7 | Spare capacity per system and signal type | 0 | 0 | API RP 554:1995 2.4.5.9 (PLC), 2.5.2.9.1 (DCS); project specification overrides |
| C8 | Every alarm set point has a priority and class | 0 | 3 | ANSI/ISA-18.2-2016 9.2.1 |
| C9 | Data sheets and index agree | 0 | 0 | Project; data sheet forms per ISA-20-1981, ISA-TR20.00.01 |
| C10 | Every I/O signal has one channel | 0 | 0 | Project |
| C11 | One system per rack; IS and non-IS on separate cards | 0 | 0 | IEC 61511-1:2003 11.2.4; IEC 60079-11 6.2.1 for the terminals |
| C12 | Redundant and spare devices are not on one card | 0 | 0 | Common-mode failure of the input card: Instrument Engineers' Handbook (Liptak); IEC 61511-1:2003 9.5 |
| C13 | Installed spare channels and spare slots | 0 | 0 | API RP 554:1995 2.4.5.9; project specification overrides |
| C14 | No card is planned for signals with an open protection concept | 0 | 4 | Project |
| C15 | Every interlock has a cause, an effect and the I/O signals for both | 0 | 0 | ISA-5.1-2009 for the tags; project |
| C16 | Every relation has an action, and a valve trips to its fail position | 0 | 6 | Project |
| C17 | Voting and reset are filled in for the SIS; cause and effect name the same SIF | 0 | 1 | IEC 61511-1:2003 clause 10 (safety requirements specification) |
| C18 | The matrix and the P&ID hold the same relations | 0 | 0 | Project |
| C19 | Loop diagram: minimum content filled in | 0 | 7 | ISA-5.4-1991 5.2 |
| C20 | Loop data and I/O List hold the same signals and channels | 0 | 0 | Project |
| C21 | A terminal and a pair are used once; IS and non-IS apart | 0 | 0 | Project; for IS and non-IS see IEC 60079-14 (text not consulted) |
| C22 | Every signal runs in numbered cables with type and length | 0 | 3 | Project |
| C23 | One cable number is one cable: same type and ends, enough pairs | 0 | 0 | Project |
| C24 | Cable schedule and loop data hold the same cables | 0 | 0 | Project |

## Findings

| Severity | Check | Item | Finding |
|---|---|---|---|
| Error | C5 | 30-P-0004A | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | 30-P-0004B | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | LT-0111 | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Error | C5 | SDV-0110 | sil_from_lopa missing: enter the value from the HAZOP/LOPA report |
| Warning | C3 | LG-0110 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | LT-0110 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | LT-0111 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0112A | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0112B | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0113A | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PI-0113B | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | PT-0110 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | SDV-0110 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C3 | TT-0110 | blank: datasheet_no, installation_detail_no, location_plan_no |
| Warning | C5 | 30-P-0004A | sif_id missing: which safety function does it belong to? |
| Warning | C5 | 30-P-0004B | sif_id missing: which safety function does it belong to? |
| Warning | C5 | LT-0111 | sif_id missing: which safety function does it belong to? |
| Warning | C5 | SDV-0110 | sif_id missing: which safety function does it belong to? |
| Warning | C8 | LT-0110 | alarm/trip limit: no value for L, H, HH; no priority for L, H, HH; no class for L, H, HH |
| Warning | C8 | LT-0111 | alarm/trip limit: no value for LL; no priority for LL; no class for LL |
| Warning | C8 | TT-0110 | alarm/trip limit: no value for H; no priority for H; no class for H |
| Warning | C14 | BPCS-CAB-01 R01 slot 5 | AI card, 3 used: protection concept still open. Fill it in the index before this layout is issued |
| Warning | C14 | SIS-CAB-01 R01 slot 3 | AI card, 1 used: protection concept still open. Fill it in the index before this layout is issued |
| Warning | C14 | SIS-CAB-01 R01 slot 4 | DI card, 2 used: protection concept still open. Fill it in the index before this layout is issued |
| Warning | C14 | SIS-CAB-01 R01 slot 5 | DO card, 1 used: protection concept still open. Fill it in the index before this layout is issued |
| Warning | C16 | UY-0101: LI-0110 H -> 30-P-0004A | action open: fill in CL, OP, ON, OFF or NONE |
| Warning | C16 | UY-0101: LI-0110 H -> 30-P-0004B | action open: fill in CL, OP, ON, OFF or NONE |
| Warning | C16 | UY-0101: LI-0110 HH -> 30-P-0004A | action open: fill in CL, OP, ON, OFF or NONE |
| Warning | C16 | UY-0101: LI-0110 HH -> 30-P-0004B | action open: fill in CL, OP, ON, OFF or NONE |
| Warning | C16 | UY-0101: LI-0110 L -> 30-P-0004A | action open: fill in CL, OP, ON, OFF or NONE |
| Warning | C16 | UY-0101: LI-0110 L -> 30-P-0004B | action open: fill in CL, OP, ON, OFF or NONE |
| Warning | C17 | I-0104 | open: voting (redundancy in the index), reset |
| Warning | C19 | 30-P-0004A | open: terminals at the device, field cable, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours |
| Warning | C19 | 30-P-0004B | open: terminals at the device, field cable, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours |
| Warning | C19 | L-0110 | open: field cable, junction box, multicable and pair, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours, protection concept (index) |
| Warning | C19 | L-0111 | open: field cable, junction box, multicable and pair, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours, protection concept (index) |
| Warning | C19 | P-0110 | open: field cable, junction box, multicable and pair, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours, protection concept (index) |
| Warning | C19 | SDV-0110 | open: terminals at the device, field cable, junction box, multicable and pair, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours, protection concept (index) |
| Warning | C19 | T-0110 | open: field cable, junction box, multicable and pair, marshalling terminals, screen, energy supply, terminals at the I/O card, core colours, protection concept (index) |
| Warning | C22 | Field cables | 17 signal(s) without a cable number: LT-0110, PT-0110, SDV-0110-ZSO, SDV-0110-ZSC, SDV-0110, TT-0110, ... |
| Warning | C22 | Multicables | 7 signal(s) without a cable number: LT-0110, PT-0110, SDV-0110-ZSO, SDV-0110-ZSC, SDV-0110, TT-0110, ... |
| Warning | C22 | System cables | 17 signal(s) without a cable number: LT-0110, PT-0110, SDV-0110-ZSO, SDV-0110-ZSC, SDV-0110, TT-0110, ... |
| Info | C6 | all | IS 0, non-IS 10, TBD 7 (TBD: protection_concept is blank) |
| Info | C7 | BPCS AI | 3 used + 1 spare = 4 |
| Info | C7 | BPCS DI | 4 used + 1 spare = 5 |
| Info | C7 | BPCS DO | 4 used + 1 spare = 5 |
| Info | C7 | SIS AI | 1 used + 1 spare = 2 |
| Info | C7 | SIS DI | 2 used + 1 spare = 3 |
| Info | C7 | SIS DO | 3 used + 2 spare = 5 |
| Info | C13 | BPCS AI TBD | 1 card(s), 3 used + 5 spare of 8 channels |
| Info | C13 | BPCS DI non-IS | 2 card(s), 4 used + 28 spare of 32 channels |
| Info | C13 | BPCS DO non-IS | 2 card(s), 4 used + 28 spare of 32 channels |
| Info | C13 | BPCS slots | 5 used + 3 spare of 8 |
| Info | C13 | SIS AI TBD | 1 card(s), 1 used + 7 spare of 8 channels |
| Info | C13 | SIS DI TBD | 1 card(s), 2 used + 14 spare of 16 channels |
| Info | C13 | SIS DO TBD | 1 card(s), 1 used + 15 spare of 16 channels |
| Info | C13 | SIS DO non-IS | 2 card(s), 2 used + 30 spare of 32 channels |
| Info | C13 | SIS slots | 5 used + 3 spare of 8 |

## I/O count

| System | Type | IS / non-IS | Used | Spare | Total |
|---|---|---|---|---|---|
| BPCS | AI | TBD | 3 | 1 | 4 |
| BPCS | DI | non-IS | 4 | 1 | 5 |
| BPCS | DO | non-IS | 4 | 1 | 5 |
| SIS | AI | TBD | 1 | 1 | 2 |
| SIS | DI | TBD | 2 | 1 | 3 |
| SIS | DO | TBD | 1 | 1 | 2 |
| SIS | DO | non-IS | 2 | 1 | 3 |

Spare = used signals x spare percentage (default 20 %), rounded up per row. Spare cabinet space is not included.

## I/O assignment

Hardware: Generic hardware, not a vendor product: replace with the values of the selected system.

| System | Signals | Channels | Cards | Racks | I/O cabinets | Terminals | Marshalling cabinets |
|---|---|---|---|---|---|---|---|
| BPCS | 11 | 72 | 5 | 1 | 1 | 144 | 1 |
| SIS | 6 | 72 | 5 | 1 | 1 | 144 | 1 |

## Cause and effect

| Interlock | System | Cause | Limit | Effect | Action |
|---|---|---|---|---|---|
| I-0104 | SIS | LSLL-0111 | LL | 30-P-0004A | OFF |
| I-0104 | SIS | LSLL-0111 | LL | 30-P-0004B | OFF |
| I-0104 | SIS | LSLL-0111 | LL | SDV-0110 | CL |
| UY-0101 | BPCS | LI-0110 | HH | 30-P-0004A | TBD |
| UY-0101 | BPCS | LI-0110 | HH | 30-P-0004B | TBD |
| UY-0101 | BPCS | LI-0110 | H | 30-P-0004A | TBD |
| UY-0101 | BPCS | LI-0110 | H | 30-P-0004B | TBD |
| UY-0101 | BPCS | LI-0110 | L | 30-P-0004A | TBD |
| UY-0101 | BPCS | LI-0110 | L | 30-P-0004B | TBD |

Preliminary engineering data. SIL, area classification and set points are inputs, and the lists need the review of the responsible I&C engineer.
