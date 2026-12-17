# shipdoc-parser

Turns shipping documents (PDF, Word and scans) into clean Markdown, and records where every word came from, so any extracted value can be traced back to its place on the page.

**[Live demo](https://dojedaro.github.io/shipdoc-parser/)**: click a word in the Markdown and see it highlighted on the original page.

```
noon-report.pdf ──> document.md       headings, lists, tables, bold and italic
                    source-map.json   every word: Markdown position -> page and box
                    chunks.json       pieces for search, cut at headings, tables kept whole
                    fields.json       vessel, IMO number, position, fuel on board, with evidence
```

## Results

Sixteen documents, scored once. They were written by a separate AI model with its own generator, after the parser was frozen at commit `ff0c6c0`. Scores run from 0 to 1. The same scorer grades all three parsers.

| Structure score | shipdoc-parser | Docling 2.159 | PyMuPDF4LLM 2.2 |
|---|---|---|---|
| Word (9 documents) | **0.989** | 0.831 | not run |
| PDF (16) | **0.932** | **0.932** | 0.794 |
| Scans (6) | **0.862** | 0.832 | 0.583 |

| Tables score | shipdoc-parser | Docling 2.159 | PyMuPDF4LLM 2.2 |
|---|---|---|---|
| Word | **1.000** | **1.000** | not run |
| PDF | 0.785 | **0.793** | 0.777 |
| Scans | **0.887** | 0.857 | 0.537 |

- **Source map:** 7,773 mapped words from the Word and PDF files were read again from the originals. None differed.
- **Fields:** from PDFs, 84 of 99 expected values were correct, 2 were wrong and 13 were left out. From scans, 27 of 31 were correct and none were wrong. Every fuel-on-board figure was among the misses, see below.
- **Bold and italic:** 0.988 on PDFs. Docling's Markdown scored 0 here and PyMuPDF4LLM's 0.983.

Sixteen documents is a small set: treat gaps of a few hundredths as ties.

### The first attempt was much worse

An earlier frozen version ran on a different hidden set of 24 documents. It scored **0.43 on PDF tables**, against 0.87 for Docling. The main cause was cell shading that Word exports as filled boxes, which the parser read as table borders. I fixed that, rebuilt the detection of tables without lines, and then had a second hidden set written, because the first had been used for tuning. Both first runs are saved unchanged in [`eval/results`](eval/results).

The second set exposed a gap too. The field rules knew fuel columns headed "ROB", and these documents wrote "On board (tonnes)" and grades such as "VLSFO 0.50%", so all 9 fuel figures in the PDFs were missed. With that fixed, PDF fields are 96 of 99 correct with none wrong, and scans 31 of 31, on the same documents. That is a score after tuning, not a hidden-set score, so it stays out of the tables above.

## Try it

```bash
pip install -e ".[ocr,api]"
shipdoc parse  eval/test2/noon-02/doc.pdf -o out/
shipdoc verify eval/test2/noon-02/doc.pdf out/source-map.json   # 100 of 100 words match the original
uvicorn shipdoc.api:app                                         # POST /parse
```

One field from `fields.json`, with the boxes that prove it:

```json
{"name": "vessel_name", "value": "BRIGID HARROW",
 "evidence": [{"page": 1, "bbox": [153.61, 78.02, 181.98, 88.02]},
              {"page": 1, "bbox": [184.24, 78.02, 222.64, 88.02]}]}
```

## How it works

1. **Read words with positions.** pdfplumber for PDFs, python-docx for Word, RapidOCR on the CPU for scans.
2. **Find the structure.** Ruled tables come from drawn lines. Tables without lines come from the empty gutters between columns. Repeated headers, footers and page numbers are removed, columns are put in reading order, and text that runs over a page break is joined.
3. **Write Markdown and the source map together**, so positions cannot drift apart. `shipdoc verify` opens the original again and compares every word.
4. **Cut chunks at headings**, with the heading path attached and table headers repeated when a long table is split.
5. **Extract fields with rules.** IMO numbers must pass their check digit. Every value points at the words it was read from.

There is no language model in this pipeline, so the same file gives the same output and nothing leaves the machine.

## Limits

- All documents are synthetic, with fictional ships and people. Real reports will contain layouts this has not seen, and scores on them may be lower.
- The scans are made from clean pages with added noise and tilt. Phone photos, stamps and handwriting are untested.
- Bold and italic are mostly lost on scans (0.08).
- Most of the lost PDF table score comes from 4 of the 16 documents, where a letterhead or a tight table without lines was split or merged wrongly.
- `verify` proves that a word was copied correctly. It does not prove that the structure around it is right, and it does not check OCR.
- English only.

## Repeat the evaluation

```bash
pip install -e ".[ocr,api,dev]"
pytest
python eval/run.py test2 --formats pdf docx scan
python eval/run.py test2 --parsers docling pymupdf4llm   # needs both installed
```

[`eval/FORMAT.md`](eval/FORMAT.md) describes the ground truth and [`eval/score.py`](eval/score.py) the scoring. CI fails if the published PDF or Word scores drop.

## Next: a small vision model

[`vlm/`](vlm) holds code to fine-tune Qwen2-VL-2B with QLoRA to read the same fields straight from page images, on a free Colab GPU. Results will be added here when the run is complete, whichever way they come out.

MIT licence.
