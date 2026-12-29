---
name: pid-to-io-list
description: Make an Instrument Index, an I/O List, I/O counts and a check report from a P&ID. Reads the _model.json of the pid-generator skill or the graph.json of its P&ID reader, and carries an edited index forward after a P&ID revision. Fills the index from uploaded instrument data sheets and reports where they disagree with the P&ID. Assigns the signals to PLC or DCS cards, racks and cabinets, with spares, and sizes the cabinets. Writes the cause and effect matrix of the interlocks and draws instrument loop diagrams, and makes the cable schedule, cable take-off and wiring diagrams. Use when the user asks for an instrument index, instrument list, I/O list, IO count, signal list, I/O assignment, card or channel allocation, cabinet layout or sizing, cause and effect matrix, C&E, interlock or trip matrix, loop diagram, loop sheet, cable schedule, cable list, junction box or termination wiring diagram, or to check or update one against a P&ID. Not for cable sizing or SIL determination.
---

# P&ID to Instrument Index and I/O List

Run the script; do not write the lists by hand. The Instrument Index is the master record and the I/O List is computed from it. Columns, signal mapping and the basis of each check: `DATA_MODEL.md`.

## Workflow

1. **Get the P&ID as data.**
   - Drawn with the pid-generator skill: use every sheet's `<name>_model.json` together, in one run.
   - Only a PDF: read it with the pid-generator skill's reader (`reader/READING.md`), which gives `graph.json`. If that skill is not installed, say so and stop; do not invent the tags.
   - Only an index (.xlsx or .csv): use `--index` alone.
2. **Run** (`pip install openpyxl` first if it is missing; without it only CSV is written):

   ```
   python3 scripts/pid_to_io.py sheet1_model.json sheet2_model.json --out out/
   python3 scripts/pid_to_io.py sheet*_model.json --index edited_index.xlsx --out out/
   ```

   Always pass the user's edited index with `--index` when there is one, otherwise their data is not carried over. Write to a new folder, never over their file.
3. **Read `out/check_report.md`** and look at the findings against the P&ID before reporting them.
4. **Deliver** `instrument_index.xlsx`, `io_list.xlsx` and `check_report.md`, with the I/O count per system and the findings that matter: C2 and C4 first, then signals without a system. On a first run the long list of blank fields (C3, C5, C8) is normal: say it is what the engineer still has to fill in.

## Data sheets

When the user uploads instrument data sheets (PDF, scan, Excel, Word), fill the index from them:

1. Read `DATASHEETS.md` for the format and the fields.
2. Read **every page** of every data sheet, as an image where it is a PDF or a scan, and write one `readings.json`. Leave out what is blank or unreadable.
3. Check each number in the readings against its page once more before running.
4. Run with the P&ID and, if there is one, the edited index:

   ```
   python3 scripts/pid_to_io.py sheet*_model.json --index edited_index.xlsx --datasheets readings.json --out out/
   ```

5. Report how many tags and fields were filled, every C9 finding (fail position first), what you could not read, and the tags that still have no data sheet. The Data Sheet Log sheet gives the file and page of each value.

Never copy a certified SIL (sil_capability) into `sil_from_lopa`.

## I/O assignment and cabinet sizing

Only when the user asks for it. Read `IO_ASSIGNMENT.md`, then run with `--assign`:

```
python3 scripts/pid_to_io.py sheet*_model.json --index edited_index.xlsx --hardware vendor.json --assignment last_io_assignment.xlsx --out out/
```

- Always pass the user's last `io_assignment.xlsx` with `--assignment` when there is one; otherwise channels that are already wired may move.
- Without `--hardware` the generic card and cabinet data are used. Say so in the answer. Fill a hardware file only from the user's vendor documents, never from memory of a product.
- Report cards, racks and cabinets per system, then C10 to C14: C11 and C12 first. With many C14 findings, say that the protection concept has to be filled in before the layout means much.

## Cause and effect matrix

Only when the user asks for it. Read `CAUSE_EFFECT.md`, then run with `--cause-effect`; pass the user's last `cause_effect.xlsx` after the flag when there is one.

- Read the notes on the P&ID next to the open actions (`TBD`). Where a note plainly says what happens ("at H the duty pump starts"), show the user the proposed action with that note and enter it only after a yes.
- Never enter a SIL, a SIF number, a voting or a set point the user did not give.
- Report first: C18 errors (a trip that is no longer drawn), C15, then open actions.
- Say that the matrix is a draft and that the IEC 62881 text was not consulted.

## Loop diagrams

Only when the user asks for them. Read `LOOP_DIAGRAMS.md`, then run with `--loops` and `--assign`; pass the user's last `io_assignment.xlsx` with `--assignment` and the edited `loop_data.xlsx` after `--loops` when there are any.

- Look at a few pages of `loop_diagrams.pdf` before delivering it.
- Never fill in a terminal, junction box, cable, pair or isolator the user did not give. Orange boxes are normal on a first issue.
- Deliver the PDF and `loop_data.xlsx`, and say that the wiring goes into the Excel file. Report C21 errors first.

## Cable schedule and wiring diagrams

Only when the user asks for them. Read `CABLES.md`, then run with `--loops <edited loop data> --cables`; pass the user's last `cable_schedule.xlsx` after `--cables` when there is one.

- Without filled loop data there are no cables to list: say so and give the user `loop_data.xlsx` to fill in.
- Never fill in a length, size, route or type the user did not give.
- Report C21 and C23 errors first, then the number of cables without a length, because the take-off leaves them out.

## Document data (cover and title block)

The Excel files are laid out as engineering documents. Client, project, unit, document numbers, revisions and an optional logo come from the `document` block of a `--config` file (see `examples/input/project-ethanol.json`). Ask once for them if the user wants an issued document; leave them blank otherwise, never invent a document number or a signature. Values typed on the Cover sheet of an edited index are read back.

## Changing something

- One device: change its row in the index (`io_signals`, e.g. `AO; ZSO:DI` or `TRIP:DO@SIS`) and run again. Never edit the I/O List.
- The whole project (signal types, spare percentage): a small JSON given with `--config`, with only the settings that differ from `scripts/config/default.json`.

## Rules

- **Never fill, suggest or estimate `sil_from_lopa` or `sif_id`**, not even when asked for a typical value: they come from the HAZOP/LOPA report. Enter them only when the user gives the value.
- Do not fill set points, ranges, alarm priorities, area classification or a sharing justification from general knowledge. Leave them blank, or `TBD` when the user says so.
- The BPCS / SIS split comes from the bubbles on the P&ID. If it looks wrong, ask; do not reassign it silently.
- Say that the output is preliminary and needs the review of the responsible I&C engineer.

## Files

- `scripts/pid_to_io.py`, `scripts/config/default.json`: the converter and its default settings
- `scripts/epc_workbook.py`: the Excel layout
- `scripts/io_assignment.py`, `scripts/config/hardware-generic.json`, `IO_ASSIGNMENT.md`: I/O assignment and cabinet sizing
- `scripts/cause_effect.py`, `CAUSE_EFFECT.md`: cause and effect matrix
- `scripts/loop_diagram.py`, `scripts/vector.py`, `LOOP_DIAGRAMS.md`: loop diagrams (SVG and PDF without extra libraries)
- `scripts/cable_schedule.py`, `CABLES.md`: cable schedule, take-off, wiring diagrams
- `scripts/datasheets.py`, `DATASHEETS.md`: filling the index from data sheets
- `templates/`: empty index and I/O List with one example row
- `examples/`: worked examples; `sh build_examples.sh` rebuilds them
- `tests/test_pid_to_io.py`: run `python3 tests/test_pid_to_io.py`
