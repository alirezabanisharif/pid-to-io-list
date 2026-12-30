# Loop diagrams

`--loops` draws one A3 instrument loop diagram per loop, and one sheet per motor, laid out after ISA-5.4-1991 and common contractor practice: process area, junction box, marshalling cabinet, system cabinet, control functions, with a device table, notes, reference drawings and a revision block.

```
python3 scripts/pid_to_io.py sheet*_model.json --index edited_index.xlsx --assign --loops --out out/
python3 scripts/pid_to_io.py sheet*_model.json --index edited_index.xlsx --assignment out/io_assignment.xlsx --loops out/loop_data.xlsx --out out2/
```

| Output | Content |
|---|---|
| `loop_diagrams.pdf` | All sheets, with a bookmark per loop |
| `loops/loop_<loop>.svg` | The same sheets, editable |
| `loop_data.xlsx` / `.csv` | One row per signal: terminals, junction box, cable, marshalling, isolator. **This is the file to edit** |

`--assign` (or `--assignment`) gives the cabinet, rack, slot and channel. Without it the I/O box stays open.

## What is drawn from where

| On the drawing | Source |
|---|---|
| Devices, line or vessel, functions, links, cascades and trips to other loops | P&ID |
| Fail position, range, alarm limits, data sheet, hook-up, Ex protection | Instrument Index |
| Signal, system, cabinet, rack, slot, channel | I/O List and I/O assignment |
| Loop title, wire numbers (`FT-0101-1`), `+` and `-` on analogue devices | Drafted; your value is kept |
| Tag of a flow element that has none on the P&ID (`FE-0101`) | Drafted; your value is kept |
| Terminals from the device to the I/O card, junction box, cables with type and core colours, isolator with supply and fuse, air or power supply, manufacturer, model, DIR / REV | You, in the loop data |

Every sheet gets its own number when `loop_diagram_number` in the project settings contains `{loop}`, for example `10-DD-01-IN-ILD-{loop}`.

An open item is an **orange box** on the sheet. The tool never invents a terminal or a cable number.

## What counts as one loop

Devices with the same loop number that are linked by a signal on the P&ID or measure the same variable. A shutdown valve that only shares the number of a transmitter gets its own sheet. A link to another loop is written at the function, for example "to I-0106 (P-102A, P-102B)". Loops without field wiring (a local gauge, a relief valve) get no sheet. More than six signals continue on a second sheet.

## Checks

| Check | What | Severity |
|---|---|---|
| C19 | Which part of the minimum content of ISA-5.4-1991 5.2 is still open, per loop | Warning |
| C20 | Loop data against the I/O List: new signals, removed signals and the wiring they leave behind, changed channels | Warning / Info |
| C21 | A terminal or a pair used twice; IS and non-IS in one cable | Error |
| C21 | IS and non-IS in one junction box, BPCS and SIS in one junction box or cable | Warning |

## How the sheets are tested

`tests/test_pid_to_io.py` reads the example P&ID files again without the converter and looks for every signal line, flow element, cabinet, slot and channel on the sheets. It also checks that no two texts overlap. It cannot check wiring data: that is the job of the engineer and of the loop check on site.

## Limits

- Two wires per signal. Thermocouples and RTDs wired direct, three and four wire devices and fieldbus segments need a sheet of their own; note them in the remarks.
- One junction box and one marshalling strip per signal.
- The sheet assumes that the screen is earthed in the marshalling cabinet only (note 3 on the drawing). Check this against the earthing philosophy of the project.
- The circuit of a motor starter is not drawn.
- An RTD is drawn with two wires; the third and fourth core are written beside the cable.
- The supply cable of a 4-wire transmitter is not drawn. An open supply is reported (C19).
- No intrinsic safety calculation. The text of IEC 60079-14 was not consulted, so separation distances are left to the engineer.
- The sheets are preliminary, for review by the responsible instrument and control engineer.
