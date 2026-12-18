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

**Third hidden set (24 documents, the hardest):** written by another model with messier wording and layouts, scored once with all code frozen.

| | shipdoc-parser | Docling 2.159 | PyMuPDF4LLM 2.2 |
|---|---|---|---|
| PDF structure | **0.806** | 0.764 | 0.668 |
| PDF tables | **0.814** | 0.773 | 0.690 |
| Scan structure (6) | 0.439 | **0.541** | 0.243 |
| Scan tables | 0.606 | **0.722** | 0.402 |

Field F1 on the same PDFs: rules alone **0.695**, rules plus the fine-tuned vision model **0.756** (scans: 0.600 to 0.727). See [the vision model](#fine-tuned-vision-model) below.

### Second hidden set

Sixteen documents, scored once before any tuning on them. They were written by a separate AI model with its own generator, and the parser was frozen at commit `23bae43` before it saw them. Scores run from 0 to 1, and one scorer grades all three parsers.

| Files | Parser | Structure | Headings | Tables | Text | Bold, italic | Headers removed | Seconds |
|---|---|---|---|---|---|---|---|---|
| Word (9) | **shipdoc-parser** | **0.989** | **0.976** | **1.000** | **1.000** | **0.988** | **1.000** | 0.7 |
| | Docling | 0.831 | 0.444 | **1.000** | **1.000** | 0.909 | **1.000** | 0.1 |
| PDF (16) | **shipdoc-parser** | **0.932** | 0.979 | 0.785 | 0.986 | **0.988** | 0.938 | 0.5 |
| | Docling | **0.932** | 0.972 | **0.793** | **0.993** | none | **1.000** | 18 |
| | PyMuPDF4LLM | 0.794 | **1.000** | 0.777 | 0.971 | 0.983 | **1.000** | 1.8 |
| Scans (6) | **shipdoc-parser** | **0.862** | 0.919 | **0.887** | 0.963 | 0.083 | **1.000** | 7 |
| | Docling | 0.832 | **0.967** | 0.857 | 0.972 | none | **1.000** | 26 |
| | PyMuPDF4LLM | 0.583 | 0.804 | 0.537 | **0.973** | none | **1.000** | 8 |

In short: it matches Docling on PDF structure, leads on Word files, and keeps bold and italic. Five of the nine Word files mark headings with bold text instead of heading styles, which explains Docling's low heading score there. Docling 2.159.1 and PyMuPDF4LLM 2.2 ran on the same laptop CPU with default settings, except that PyMuPDF4LLM was told to skip headers and footers. Seconds are per document and only a rough guide.

- **Source map:** 7,773 mapped words from the Word and PDF files were read again from the originals. None differed.
- **Fields:** from PDFs, 84 of 99 expected values were correct, 2 were wrong and 13 were left out. From scans, 27 of 31 were correct, and from Word files 52 of 60, with none wrong in either. Every fuel-on-board figure in the PDFs was missed, see below.

Sixteen documents is a small set: treat gaps of a few hundredths as ties.

### The first attempt was much worse

An earlier frozen version ran on a different hidden set of 24 documents. It scored **0.43 on PDF tables**, against 0.87 for Docling. The main cause was cell shading that Word exports as filled boxes, which the parser read as table borders. I fixed that, rebuilt the detection of tables without lines, and then had a second hidden set written, because the first had been used for tuning. Both first runs are saved unchanged in [`eval/results`](eval/results).

The second set exposed a gap too. The field rules knew fuel columns headed "ROB", and these documents wrote "On board (tonnes)" and grades such as "VLSFO 0.50%", so all 9 fuel figures in the PDFs were missed. I then fixed the failures this set exposed (fuel, some vessel names, one date format, a speed label). On the same documents, correct fields are now 96 of 99 on PDFs, 59 of 60 on Word files and 31 of 31 on scans. Those are scores after tuning, not hidden-set scores, so they stay out of the table above.

## Try it

```bash
pip install -e ".[ocr,api]"
shipdoc parse  eval/test2/noon-02/doc.pdf -o out/
shipdoc verify eval/test2/noon-02/doc.pdf out/source-map.json   # 100 of 100 words match the original
uvicorn shipdoc.api:app                                         # POST /parse
```

Python 3.11 or newer. One field from `fields.json`, with the boxes that prove it:

```json
{"name": "vessel_name", "value": "BRIGID HARROW",
 "evidence": [{"page": 1, "bbox": [153.61, 78.02, 181.98, 88.02]},
              {"page": 1, "bbox": [184.24, 78.02, 222.64, 88.02]}]}
```

## How it works

1. **Read words with positions.** pdfplumber for PDFs, python-docx for Word, RapidOCR on the CPU for scanned pages, decided page by page. Filled PDF form fields, Word links, tracked insertions, text boxes and nested tables are read too, and pages stored sideways are turned first.
2. **Find the structure.** Ruled tables come from drawn lines. Tables without lines come from the empty gutters between columns. Columns are put in reading order, and text that runs over a page break is joined.
3. **Write Markdown and the source map together**, so positions cannot drift apart. `shipdoc verify` opens the original again and compares every word.
4. **Never drop text silently.** Page headers and footers, rotated stamps, ticked boxes, comments, footnotes and tracked deletions stay out of the Markdown but are listed in the source map under `omitted`, with the reason. A test checks that every character of all 49 PDFs and 27 Word files here is in one place or the other, apart from list numbers and bullets, which Markdown writes itself.
5. **Cut chunks at headings**, with the heading path attached and table headers repeated when a long table is split.
6. **Extract fields with rules.** IMO numbers must pass their check digit. Every value points at the words it was read from.

There is no language model in this pipeline, so the same file gives the same output and nothing leaves the machine.

## Limits

- All documents are synthetic, with fictional ships and people. Real reports will contain layouts this has not seen, and scores on them may be lower.
- The scans are made from clean pages with added noise and tilt. Phone photos, stamps and handwriting are untested.
- Bold and italic are mostly lost on scans (0.08).
- Most of the lost PDF table score comes from 4 of the 16 documents, where a letterhead or a tight table without lines was split or merged wrongly.
- `verify` proves that a word was copied correctly. It does not prove that the structure around it is right, and it does not check OCR.
- Text printed sideways, such as vertical column labels, is listed under `omitted` and not placed in its table.
- Text inside a picture on a normal typed page is not read. If a picture covers most of the page, the parser prints a warning.
- English only.

## Repeat the evaluation

```bash
pip install -e ".[ocr,api,dev]"
pytest
python eval/run.py test2 --formats pdf docx scan
pip install -e ".[compare]" && python eval/run.py test2 --parsers docling pymupdf4llm
```

[`eval/FORMAT.md`](eval/FORMAT.md) describes the ground truth and [`eval/score.py`](eval/score.py) the scoring. CI fails if the published PDF or Word scores drop. The saved outputs of all three parsers are in `eval/results`. Regenerating the Word documents needs Windows and Word; running the evaluation does not.

## Side experiment: learning from unlabelled documents

Labelling documents is slow, so [`ner/`](ner) asks how far 30 labelled ones can go. A small tagger (logistic regression on words and their surroundings) labels new documents itself and learns from the pieces it is sure about. F1 on the ten text and number fields, mean of five random choices of the 30:

| Training data | Same generator as training | `test2`, another generator |
|---|---|---|
| 30 labelled | 0.934 | 0.555 |
| + 670 unlabelled from the same generator | 0.955 | **0.645** |
| + 24 unlabelled from the test's generator | 0.955 | 0.634 |
| All 700 labelled (upper reference) | 0.984 | 0.675 |

Self-training closed about three quarters of the gap to full labels, and helped in all five repeats. The 24 unlabelled documents from the test's own source added nothing. The tagger stays far below the hand-written rules, which scored 0.955 on the same fields in their frozen run, so the parser keeps the rules.

The data and the run are versioned with DVC: `pip install -e ".[ner]" && dvc repro` rebuilds both, and a second run gave identical numbers.

## Fine-tuned vision model

[`vlm/`](vlm) fine-tunes Qwen2-VL-2B with QLoRA (4-bit base, LoRA rank 16) to read eleven fields from a page image. Training used 700 synthetic pages from its own generator, two epochs on a free Colab T4, about 2.5 hours. [`vlm/colab.ipynb`](vlm/colab.ipynb) repeats the whole run.

| Field F1, 54 files of the first two hidden sets | Precision | Recall | F1 |
|---|---|---|---|
| Qwen2-VL-2B as published | 0.382 | 0.665 | 0.485 |
| After fine-tuning | 0.637 | 0.837 | **0.723** |

The model finds more fields than the rules but invents others, so [`vlm/combine.py`](vlm/combine.py) lets it fill only fields the rules left empty, only for vessel, voyage, date, IMO number and fuel on board, and only with a value printed in the document. Those choices were made on the first two sets (rules 0.908 to 0.964 and 0.838 to 0.915 there) and frozen at commit `91ac0a4` before the third set was scored, where rules plus model reached 0.756 against 0.695. On scans the model alone (0.742) beat both.

MIT licence.
