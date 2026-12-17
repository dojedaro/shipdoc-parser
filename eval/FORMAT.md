# Test document format

Each document is a folder: `eval/<split>/<id>/`

| File | What |
|---|---|
| `doc.pdf` | born-digital PDF (always) |
| `doc.docx` | Word source, when the document was made in Word |
| `scan.pdf` | image-only version of `doc.pdf`, some documents only |
| `truth.json` | ground truth, written by the generator from the same content |

`truth.json`:

```json
{
  "id": "noon-01",
  "kind": "noon report",
  "origin": "docx | reportlab",
  "furniture": ["running header text", "Page 1 of 2"],
  "blocks": [
    {"type": "heading", "level": 1, "runs": [{"t": "NOON REPORT", "b": true, "i": false}]},
    {"type": "paragraph", "runs": [{"t": "Vessel proceeded at ", "b": false, "i": false}, {"t": "full sea speed", "b": true, "i": false}]},
    {"type": "list_item", "ordered": false, "runs": [{"t": "...", "b": false, "i": false}]},
    {"type": "table", "rows": [["Fuel", "ROB (MT)"], ["VLSFO", "412.6"]]}
  ],
  "fields": {"vessel_name": "...", "imo_number": "..."}
}
```

- `blocks` are in human reading order. `level` is the visual heading depth, 1 to 3.
- `furniture` is repeated page headers, footers and page numbers: a correct parse leaves them out.
- A paragraph or table that continues on the next page is one block.
- Table cells are plain text. Empty cells are `""`. A merged cell has its text in the top-left position and `""` elsewhere.
- Bold table text is not scored. A heading's own boldness is not scored.
- `fields` uses only these keys, and only when the document states them: `vessel_name`, `imo_number`, `voyage_number`, `report_date` (ISO), `port_of_loading`, `port_of_discharge`, `latitude`, `longitude`, `fuel_rob` (object, grade to metric tonnes as a number), `distance_nm` (number), `average_speed_kn` (number). Values are as printed, except dates and numbers.
