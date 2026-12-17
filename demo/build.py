"""Build the static demo in docs/: parsed documents, page images and one HTML page.

    python demo/build.py eval/heldout/noon-01/doc.pdf eval/heldout/noon-01/scan.pdf ...

The page only replays saved parses. It calls no server.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium

from shipdoc import parse
from shipdoc.sourcemap import verify

HERE = Path(__file__).parent
OUT = HERE.parent / "docs"
WIDTH = 1100  # pixels per page image


def entry(path: Path) -> dict[str, Any]:
    """Everything the page needs for one document, in a compact form."""
    result = parse(path)
    sm = result.source_map
    doc_id = f"{path.parent.name}-{path.stem}"
    pages = []
    pdf = pdfium.PdfDocument(str(path))
    for i, page in enumerate(pdf, 1):
        width, height = page.get_size()
        name = f"pages/{doc_id}-{i}.webp"
        page.render(scale=WIDTH / width).to_pil().convert("L").save(OUT / name, quality=72)
        pages.append({"image": name, "width": width, "height": height})
    truth = json.loads((path.parent / "truth.json").read_text(encoding="utf-8"))
    mismatches = None if sm["method"] == "ocr" else len(verify(sm, path))
    index = {json.dumps(s["source"]): i for i, s in enumerate(sm["segments"])}
    return {
        "id": doc_id,
        "title": truth["kind"].capitalize() + (" (scan)" if sm["method"] == "ocr" else ""),
        "method": sm["method"],
        "mismatches": mismatches,
        "pages": pages,
        "markdown": result.markdown,
        "blocks": [[b["kind"], *b["md"]] for b in sm["blocks"]],
        "segments": [[*s["md"], s["source"]["page"], *s["source"]["bbox"]] for s in sm["segments"]],
        "fields": [
            {
                "name": f["name"],
                "value": f["value"],
                "segments": [index[json.dumps(e)] for e in f["evidence"] if json.dumps(e) in index],
            }
            for f in result.fields
        ],
        "chunks": [{"headings": c["headings"], "md": c["md"]} for c in result.chunks],
    }


def main(paths: list[str]) -> None:
    (OUT / "pages").mkdir(parents=True, exist_ok=True)
    documents = [entry(Path(p)) for p in paths]
    data = json.dumps(documents, ensure_ascii=False, separators=(",", ":"))
    (OUT / "data.js").write_text(f"window.DOCUMENTS={data};\n", encoding="utf-8", newline="\n")
    shutil.copyfile(HERE / "index.html", OUT / "index.html")
    (OUT / ".nojekyll").write_text("")
    print(f"{len(documents)} documents -> {OUT / 'index.html'}")


if __name__ == "__main__":
    main(sys.argv[1:])
