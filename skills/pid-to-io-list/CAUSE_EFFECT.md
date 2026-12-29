# Cause and effect matrix

`--cause-effect` reads the interlocks drawn on the P&ID and writes them as a matrix: which cause makes which valve or motor act.

```
python3 scripts/pid_to_io.py sheet*_model.json --index edited_index.xlsx --cause-effect --out out/
python3 scripts/pid_to_io.py sheet*_model.json --index edited_index.xlsx --cause-effect last/cause_effect.xlsx --out out/
```

| Sheet | Content |
|---|---|
| Matrix | Causes in rows, effects in columns, the action in the cell, the notes printed on the P&ID below. Drawn from the Relations sheet |
| Relations | One row per cause, limit and effect. **This is the sheet to edit** |
| Open Items | Findings of checks C15 to C18, and the missing SIL values |

## How a relation is found

1. **Logic:** every interlock bubble (`I`, `IS`) and every logic function (`UY`, `UC`, `US`) in the DCS, PLC or SIS. A shared function that switches a motor or an on/off valve without such a bubble counts as its own logic. Modulating control is not listed.
2. **Causes:** the functions with a signal into the logic, and the field sensor behind each. When the tag does not give the limit (`LI-0110`), every limit letter drawn at the bubble (H, HH, L) becomes a cause.
3. **Effects:** the valves and motors reached from the logic, also through another function (`through FIC-0101` in the remarks). Another interlock as effect gets the action `TRIP`.
4. **Action:** drafted only for a trip. A motor stops (`OFF`), a valve goes to its fail position (FC gives `CL`, FO gives `OP`). Anything else stays `TBD`: a line on a P&ID shows that two items are linked, not what the link does.

Every cause acts alone (OR). Voting between sensors is in the Voting column. Logic that needs two different causes together (AND), sequences and permissives do not fit in this matrix: describe them in the remarks and the control philosophy.

## Who fills what

| Columns | Source |
|---|---|
| Cause, sensor, limit, effect, P&ID | P&ID, refreshed on every run |
| Set point, voting, SIF, SIL, fail position, descriptions | Instrument Index, refreshed on every run |
| Output signal | I/O List |
| `action` | Drafted for a trip; your value is kept |
| `time_delay`, `reset`, `bypass`, `remarks` | The engineer |

`action` takes `CL`, `OP`, `ON`, `OFF`, or `NONE` when a cause was looked at and does nothing to that effect. The SIL is copied from the index, where it comes from the HAZOP/LOPA report. It is never computed or filled.

A relation that is no longer drawn on the P&ID stays in the matrix and is reported as an error, so a trip cannot disappear unnoticed. Rows you add by hand are kept and reported as not drawn.

## Checks

| Check | What | Severity |
|---|---|---|
| C15 | Interlock without a cause or effect, trip function that goes nowhere, cause without a sensor or input signal, effect without an output signal in the same system | Error; warning when the limit is not drawn |
| C16 | Open or unknown action, valve that trips against its fail position | Error for the SIS, warning otherwise |
| C17 | Voting or reset open in the SIS, cause and effect with different SIF numbers | Warning |
| C18 | Differences between the matrix and the P&ID | Error, warning or info |

## Sources

- ANSI/ISA-5.06.01-2007: interlock matrix as part of the functional requirements
- IEC 62881: only the corrigendum of 2019 was available, with its example of the minimum content. The standard itself was **not** consulted, so no conformity is claimed
- IEC 61511-1:2003 clause 10: what the safety requirements specification has to contain
- B. Fernández et al., "Cause-and-effect matrix specifications for safety critical systems at CERN", ICALEPCS 2019

The matrix is a draft for the review of the process, safety and I&C engineers. It does not replace the safety requirements specification.

## Logic letters of the project

`I` and `IS` are read as interlocks, `UC`, `US` and `UY` as other logic. Many companies use their own letters, for example `E` for emergency shutdown. Add them in the project file:

```json
{"logic_letters": {"trip": ["I", "IS", "E"], "other": ["UC", "US", "UY", "D"]}}
```

`trip`: the action follows from the fail position or the motor. `other`: the action stays open. A single letter in a PLC or SIS bubble that is not in the list is reported by C15.
