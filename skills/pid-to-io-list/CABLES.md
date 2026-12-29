# Cable schedule and wiring diagrams

`--cables` makes the cable schedule, the cable take-off and the wiring diagrams of junction boxes and marshalling strips from the loop data. Nothing is typed twice: a cable exists because a signal in `loop_data.xlsx` runs through it.

```
python3 scripts/pid_to_io.py sheet*_model.json --index edited_index.xlsx --assignment io_assignment.xlsx --loops loop_data.xlsx --cables --out out/
python3 scripts/pid_to_io.py ... --loops loop_data.xlsx --cables out/cable_schedule.xlsx --out out2/
```

| Output | Content |
|---|---|
| `cable_schedule.xlsx` / `.csv` | One row per cable, take-off per type and size, open items. Yellow columns are yours |
| `wiring_diagrams.pdf`, `wiring/*.svg` | One A3 sheet per junction box and terminal strip, 14 signals per sheet: device, cable, core, terminal, pair, isolator, card |

## Who fills what

| Columns | Source |
|---|---|
| Number, type, ends, signals, pairs used and spare | Loop data, refreshed on every run. Change them there |
| Type of a system cable | You, in the cable schedule (the loop data has no column for it) |
| Conductor size, route, length, glands, drum, remarks | You, in the cable schedule; kept on the next run |

The capacity is read from the type: write `16 pair, screened` or `8 core, screened`. A signal takes one pair or two cores. A motor cable runs from the motor control centre straight to the marshalling cabinet.

## Take-off

Length per type and conductor size, plus an allowance, rounded up per row. Cables without a length are counted separately and are not in the metres. Glands: two per field cable and multicable, none for system cables. Settings in the project file:

```json
{"cables": {"length_allowance_percent": 10, "spare_pair_percent": 20}}
```

Both values are placeholders of this tool, not taken from a standard. Use those of your project.

## Checks

| Check | What | Severity |
|---|---|---|
| C22 | Signals without a cable number; cables without type, ends or length | Warning |
| C23 | One number with different types or ends, or used for two kinds of cable; more pairs used than the cable has | Error |
| C23 | Too few spare pairs; analogue and digital signals in one multicable | Warning |
| C24 | Cables that are new, or no longer in the loop data | Info / Warning |

IS and non-IS in one cable, and a pair or terminal used twice, are reported by C21 (see `LOOP_DIAGRAMS.md`).

## Limits

- No cable sizing, voltage drop or intrinsic safety calculation.
- No routing: lengths come from you, not from a layout.
- Power, earthing, fibre and network cables are not in the loop data, so they are not in the schedule.
- Preliminary, for review by the responsible instrument and control engineer.
