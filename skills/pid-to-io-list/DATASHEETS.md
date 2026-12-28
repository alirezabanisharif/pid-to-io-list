# Filling the index from data sheets

Each data sheet is read once into a small readings file. `pid_to_io.py --datasheets readings.json` puts the values in the index, logs the file and page of each one, and reports what does not agree.

## Reading a data sheet

Look at every page as an image as well as text: on scanned or filled-in forms the text layer is often missing or in the wrong column. Write down only what the sheet states. A field that is blank, "by vendor", "later" or illegible is left out of the readings, not guessed.

```json
{
 "format": "datasheet-readings/1",
 "datasheets": [
  {
   "tags": ["FT-0101"],
   "datasheet_no": "DS-FT-0101",
   "source": {"file": "DS-FT-0101.pdf", "page": 1},
   "values": {
    "instrument_type": "Differential pressure flow transmitter",
    "range_min": 0, "range_max": 12000, "range_units": "kg/h",
    "signal_spec": "4-20 mA HART",
    "hazardous_area": "Zone 2 IIA T3",
    "protection_concept": "Ex ia",
    "line_or_equipment": "4\"-P-10100-A1-N"
   }
  }
 ]
}
```

One entry per data sheet. If one sheet covers several tags with the same values, list them all in `tags`; if a table gives different values per tag, write one entry per tag with the same `datasheet_no`.

| Field | Take it from |
|---|---|
| `range_min`, `range_max`, `range_units` | **Calibrated** range or set range, not the sensor's maximum range (URL/LRL). All three together |
| `alarm_LL`, `alarm_L`, `alarm_H`, `alarm_HH` | Set points printed on the sheet, e.g. of a switch |
| `instrument_type` | Type or description of the instrument |
| `signal_spec` | Output signal of a transmitter, input signal of a positioner |
| `hazardous_area` | Area classification the instrument is specified for |
| `protection_concept` | Ex protection, e.g. Ex ia, Ex d. Not the full certificate number |
| `fail_or_normal_state` | FC, FO or FL; "Fail closed" and "Fail open" are understood |
| `pid_drawing`, `line_or_equipment` | Compared with the P&ID, never filled in |
| `sil_capability` (next to `values`) | SIL the device is certified for, e.g. "SIL 2 capable" |

## Rules

- **An index value is never overwritten.** Blank and TBD fields are filled; a different value is reported under check C9 with the file and page. A different fail position is an error, everything else a warning.
- **`sil_capability` is not the target SIL.** What a device is certified for says nothing about the risk reduction the process needs. It goes in the log only, and a readings file with `sil_from_lopa` or `sif_id` is refused.
- A data sheet for a tag that is not on the P&ID is reported, not added.
