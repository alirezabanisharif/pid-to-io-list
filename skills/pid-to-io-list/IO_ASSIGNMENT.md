# I/O assignment and cabinet sizing

`--assign` gives every signal of the I/O List a cabinet, rack, slot and channel, and sizes the cabinets from the result. Rules are in our own words with the clause they come from.

```
python3 scripts/pid_to_io.py sheet*_model.json --index edited_index.xlsx --assign --out out/
python3 scripts/pid_to_io.py sheet*_model.json --index edited_index.xlsx --hardware vendor.json --assignment last/io_assignment.xlsx --out out/
```

| Output | Content |
|---|---|
| `io_assignment.xlsx` | Cover, Cabinet Layout (one block per cabinet), Channel List (every channel, used or spare), Cabinet Sizing |
| `io_assignment.csv` | The channel list |
| `io_list.xlsx` / `.csv` | The columns `cabinet`, `rack`, `slot`, `channel` are filled |

## Rules

1. BPCS, SIS and F&G each get their own racks and cabinets. IEC 61511-1:2003 11.2.4 asks for a separate and independent BPCS unless it is qualified to that standard; separate cabinets are the project rule used here to get there.
2. A card holds one system, one signal type, and only IS or only non-IS signals. IEC 60079-11 6.2.1 covers the separation at the terminals; one kind per card keeps the wiring apart. Installation rules are in IEC 60079-14, which was not consulted.
3. Devices that back each other up go on different cards: the same number with suffix A to D (P-101A and P-101B), and voted devices (`1oo2`, `2oo3`...) with the same `sif_id` and measured variable. A shared input card is a common-mode failure (Instrument Engineers' Handbook, 4th edition, volume 1). Voting is only known when `redundancy` and `sif_id` are filled in the index. Set `separate_redundant` to `false` to turn the rule off.
4. A new card is filled only so far that the spare percentage (`spare_percent` in the project settings, 20 % by default) stays free, and a new rack keeps `spare_slot_percent` free. API RP 554:1995 2.4.5.9 gives 20 % spare capacity plus 20 % spare space for a PLC; the project specification overrides it.
5. A signal whose protection concept is open goes on a separate TBD card and is reported. It is never treated as non-IS.
6. Package signals are left to the package vendor.

## Revisions

Give the last issue back with `--assignment`:

- a signal that is still in the I/O List keeps its channel
- a removed signal gives its channel free
- a new signal takes an installed spare first, then a new card in a spare slot, then a new rack
- a signal whose system, type or IS / non-IS changed moves, with a warning

To move a signal yourself, move its I/O tag to another row of the Channel List and run again. The checks run on your version too.

## Hardware

`scripts/config/hardware-generic.json` is **generic, not a vendor product**. Its numbers are placeholders for a first estimate. Put the values of the selected system in a JSON file with only what differs:

```json
{
  "name": "Selected PLC, quotation rev. 2",
  "channels": {"default": {"AI": 16, "AO": 8, "DI": 32, "DO": 32}, "SIS": {"AI": 16, "AO": 8, "DI": 16, "DO": 8}},
  "slots_per_rack": 10
}
```

| Setting | Meaning |
|---|---|
| `channels` | Channels per card and type; `default`, and per system where it differs |
| `slots_per_rack` | Slots for I/O cards, without power supply, controller and network |
| `racks_per_cabinet` | Racks in one I/O cabinet |
| `spare_slot_percent` | Spare slots, in percent of the used ones |
| `marshalling` | Terminals per channel, terminal and isolator width, usable DIN rail per cabinet, spare space |

The marshalling estimate wires every installed channel, spares included: rail = channels x terminals x terminal width + IS channels x isolator width, plus the spare space.

## Checks

| Check | What | Severity |
|---|---|---|
| C10 | Every signal has one channel; also lists what was moved, added or freed since the last issue | Error / Warning / Info |
| C11 | One system per rack | Error |
| C12 | Redundant and spare devices on one card | Error for the SIS, warning otherwise |
| C13 | Installed spare channels and spare slots | Warning / Info |
| C14 | Cards planned for signals without a protection concept | Warning |

## Not included

Controllers, power supplies, network, relays, cable entry, heat load and temperature rise. Redundant I/O cards are not modelled: count them in the hardware file or by hand. The result is a preliminary layout for review by the responsible I&C engineer and the system vendor.
