#!/bin/sh
# Rebuild every example output.
cd "$(dirname "$0")" || exit 1
I=examples/input
python3 scripts/pid_to_io.py $I/ethanol-column-pid-1_model.json $I/ethanol-column-pid-2_model.json --config $I/project-ethanol.json --out examples/ethanol-column
python3 scripts/pid_to_io.py $I/ethanol-column-pid-1_model.json $I/ethanol-column-pid-2_model.json --config $I/project-ethanol.json --datasheets examples/datasheets/sample-readings.json --out examples/ethanol-column-with-datasheets
python3 scripts/pid_to_io.py $I/flare-ko-drum-pid_model.json --config $I/project-flare.json --assign --cause-effect --loops --cables --out examples/flare-ko-drum
python3 scripts/pid_to_io.py $I/check-demo-pid_model.json --out examples/check-demo
python3 scripts/pid_to_io.py $I/check-demo-graph.json --out examples/check-demo-from-pdf
python3 scripts/pid_to_io.py $I/ethanol-column-pid-1_model.json $I/ethanol-column-pid-2_model.json --index $I/ethanol-index-protection-filled.csv --config $I/project-ethanol.json --assign --cause-effect --loops $I/ethanol-loop-data-filled.csv --cables $I/ethanol-cable-schedule-filled.csv --out examples/ethanol-column-assigned
