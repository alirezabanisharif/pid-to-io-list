# P&ID to Instrument Index and I/O List

Turns the JSON of a P&ID, and the instrument data sheets if you have them, into an Instrument Index, an I/O List, a channel assignment with cabinet sizing, a cause and effect matrix, loop diagrams, a cable schedule with wiring diagrams, and a check report. A tag drawn on the P&ID is never typed again.

![A P&ID, the index rows and the I/O rows made from it](skills/pid-to-io-list/images/pid-to-lists.png)

*Two tags followed from the drawing to the lists. LT-0111 feeds an SIS bubble, so its AI belongs to the SIS; the LSLL bubble is logic and gets no I/O. SDV-0110 gives a solenoid output and two limit switches.*

It reads `<name>_model.json` from [claude-pid-generator](https://github.com/alirezabanisharif/claude-pid-generator), or `graph.json` from its P&ID reader when all you have is a PDF. The accepted formats are `pid-model/1` and `pid-graph/1`.

## Engineering documents, not raw tables

The Excel files are laid out the way an EPC contractor issues them: a cover with revision table and reference P&IDs, a title block on every sheet, grouped headers, filters, frozen panes and A3 print setup with document number and page count.

![Instrument Index](skills/pid-to-io-list/images/instrument-index.png)

*Instrument Index of the two-sheet ethanol column. Header colours show who owns a column: blue follows the P&ID, green is a draft, yellow is for the engineer. Orange is TBD, red is a missing SIL. [Excel](skills/pid-to-io-list/examples/ethanol-column/instrument_index.xlsx)*

![I/O List](skills/pid-to-io-list/images/io-list.png)

*I/O List of the same unit. [Excel](skills/pid-to-io-list/examples/ethanol-column/io_list.xlsx)*

| Cover | I/O summary |
|---|---|
| ![Cover sheet](skills/pid-to-io-list/images/cover.png) | ![I/O summary](skills/pid-to-io-list/images/io-summary.png) |

Company, client, project, document numbers, revisions and logo come from a small JSON file ([example](skills/pid-to-io-list/examples/input/project-ethanol.json)) given with `--config`, or are typed on the Cover sheet and read back on the next run.

## Upload the data sheets and it fills the index

Attach the instrument data sheets (PDF, scan, Excel or Word) in the same chat. Claude reads every page and fills ranges, units, signal, area classification, Ex protection and data sheet numbers. The rules are strict on purpose:

- a value that is already in the index is never overwritten, a difference is reported with file and page
- a fail position that differs from the P&ID is an error
- the SIL a device is certified for is logged, never used as the SIL the process needs

![Instrument Index filled from data sheets](skills/pid-to-io-list/images/from-datasheets.png)

*Five sample data sheets read into the ethanol column index. FV-0101 fails closed on the P&ID and open on its data sheet: the tool keeps the index and reports it. [Data sheets](skills/pid-to-io-list/examples/datasheets/sample-datasheets.pdf) · [Readings](skills/pid-to-io-list/examples/datasheets/sample-readings.json) · [Excel](skills/pid-to-io-list/examples/ethanol-column-with-datasheets/instrument_index.xlsx) · [Format](skills/pid-to-io-list/DATASHEETS.md)*

## From the I/O List to cards and cabinets

With `--assign` every signal gets a cabinet, rack, slot and channel, and the cabinets are sized with their spares:

- BPCS and SIS in separate cabinets, IS and non-IS on separate cards
- pump A and pump B, and voted transmitters, never on the same card
- 20 % spare channels and slots by default
- after a P&ID revision, a signal that was already assigned keeps its channel

![Cabinet layout](skills/pid-to-io-list/images/cabinet-layout.png)

*Ethanol column, with sample protection concepts filled in. [Excel](skills/pid-to-io-list/examples/ethanol-column-assigned/io_assignment.xlsx) · [Rules and hardware settings](skills/pid-to-io-list/IO_ASSIGNMENT.md)*

The card sizes and cabinet dimensions are generic placeholders. Replace them with the data of your PLC or DCS in a small JSON file.

## The interlocks as a cause and effect matrix

`--cause-effect` follows every interlock on the P&ID from its sensor to the valves and motors it acts on.

![Cause and effect matrix](skills/pid-to-io-list/images/cause-effect.png)

*Flare knock-out drum. The trip actions are drafted from the fail position. The pump logic stays TBD, because a P&ID line does not say whether it starts or stops the pump: the note below the matrix does, and the engineer fills it in. [Excel](skills/pid-to-io-list/examples/flare-ko-drum/cause_effect.xlsx) · [Rules](skills/pid-to-io-list/CAUSE_EFFECT.md)*

After a P&ID revision your entries are kept, and a trip that is no longer drawn is reported as an error instead of vanishing.

## A loop diagram for every loop

`--loops` draws an A3 sheet per loop after ISA-5.4: field, junction box, marshalling, I/O cabinet and control functions, as PDF and editable SVG.

![Loop diagram](skills/pid-to-io-list/images/loop-diagram.png)

*Flow control loop of the ethanol column, with sample wiring data. [All sheets](skills/pid-to-io-list/examples/ethanol-column-assigned/loop_diagrams.pdf) · [Sheets before the wiring is filled in](skills/pid-to-io-list/examples/flare-ko-drum/loop_diagrams.pdf) · [Rules](skills/pid-to-io-list/LOOP_DIAGRAMS.md)*

Terminals and cables are not on a P&ID, so the tool leaves them as orange boxes. Fill them in once in `loop_data.xlsx`; they are kept on the next run and checked for double use.

## Cable schedule and wiring diagrams

`--cables` turns the same loop data into a cable schedule, a take-off per cable type and a wiring diagram for every junction box and marshalling strip.

![Wiring diagram of a junction box](skills/pid-to-io-list/images/wiring-diagram.png)

*Junction box JB-101, with sample wiring data. [All wiring diagrams](skills/pid-to-io-list/examples/ethanol-column-assigned/wiring_diagrams.pdf) · [Cable schedule](skills/pid-to-io-list/examples/ethanol-column-assigned/cable_schedule.xlsx) · [Rules](skills/pid-to-io-list/CABLES.md)*

It reports a cable number with two types or two ends, a pair that does not exist, and too few spare pairs. Lengths and sizes are yours to fill in.

## Install in Claude

**Claude.ai or the desktop app:** on this page choose Code, Download ZIP, and upload that zip on the "Upload a plugin" page. If the page says it finds no manifest, unzip it and zip the contents of the folder again, so that `.claude-plugin` sits at the top of the zip.

**Claude Code:**

```
/plugin marketplace add alirezabanisharif/pid-to-io-list
/plugin install pid-to-io-list@pid-to-io-list
```

Then ask: *"Make the instrument index and I/O list from this P&ID and these data sheets"*, with the files attached.

## Or run the script yourself

It is plain Python and works without Claude:

```
cd skills/pid-to-io-list
pip install openpyxl          # only for the Excel files; CSV works without it

python3 scripts/pid_to_io.py sheet1_model.json sheet2_model.json --out out/
```

| Output | Content |
|---|---|
| `instrument_index.xlsx` / `.csv` | One row per instrument: the master record. Excel adds the cover, the open items and a legend |
| `io_list.xlsx` / `.csv` | One row per signal, with cover and I/O summary in Excel |
| `io_summary.csv` | Counts by system, signal type and IS / non-IS, with spares |
| `io_assignment.xlsx` / `.csv` | With `--assign`: cabinet layout, channel list with spares, cabinet sizing |
| `cause_effect.xlsx` / `.csv` | With `--cause-effect`: matrix, list of relations, open items |
| `loop_diagrams.pdf`, `loops/*.svg`, `loop_data.xlsx` | With `--loops`: the sheets and the wiring data behind them |
| `cable_schedule.xlsx` / `.csv`, `wiring_diagrams.pdf`, `wiring/*.svg` | With `--cables`: schedule, take-off and wiring diagrams |
| `check_report.md` | Findings of checks C1 to C24, each with its clause |

## Working with it

1. Run it on the P&ID set. The first report is full of open items: that is the list of what the index still needs.
2. Fill in `instrument_index.xlsx`. Header colours: blue follows the P&ID, green is a draft you can change, yellow is yours to fill.
3. Run it again with the edited index, after a P&ID revision or just to refresh the lists:

```
python3 scripts/pid_to_io.py sheet1_rev_c.json sheet2_model.json --index out/instrument_index.xlsx --out out/
```

What the P&ID says is refreshed, what you filled in is kept, and every difference is noted in the report. Never edit the I/O List: change the index and run again.

The Excel lists hold a hidden row with the field names above the header; leave it in place, the tool needs it to read your edits. Edit the Excel file rather than the CSV: Excel drops the leading zero of a loop number like 0110 when it opens a CSV.

## Signals

The default mapping (`scripts/config/default.json`) gives a transmitter one AI, a control valve one AO, a field switch one DI, an on/off valve one DO and two DI, and a motor its MCC signals. Change it for a project with `--config project.json`, or for one device in the `io_signals` column:

```
AI                      one signal, tagged as the instrument
DO; ZSO:DI; ZSC:DI      XV-201, XV-201-ZSO, XV-201-ZSC
TRIP:DO@SIS             this signal belongs to the SIS
none                    no I/O
```

An LSLL drawn as a DCS or SIS bubble is a software limit on a transmitter, so it gets no DI.

## What it does not do

- It never computes, suggests or fills a SIL. The value comes from the HAZOP/LOPA team; the tool only reports that it is missing.
- It does not classify hazardous areas.
- The cabinet sizing covers I/O cards and marshalling only: no controllers, power supplies, heat load or vendor rules.
- The BPCS / SIS split is read from the bubbles on the P&ID, so it is as good as the drawing.
- The output is preliminary and needs the review of the responsible I&C engineer.

The columns, the mapping and the basis of each check are in [DATA_MODEL.md](skills/pid-to-io-list/DATA_MODEL.md). Rules are written in our own words with a clause reference; no standard text is in this repository.

## Examples and tests

In `skills/pid-to-io-list`, `sh build_examples.sh` rebuilds `examples/`: a two-sheet distillation column (also with data sheets and with I/O assignment), a flare knock-out drum, a sheet with planted faults, and that same sheet read back from its PDF. `python3 tests/test_pid_to_io.py` runs the tests.

MIT License.
