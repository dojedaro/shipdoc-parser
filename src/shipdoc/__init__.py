"""Structure-aware parsing of shipping documents: PDF/DOCX to Markdown plus source-map.json."""

from .pipeline import ParseResult, UnsupportedDocument, parse

__all__ = ["ParseResult", "UnsupportedDocument", "parse"]
__version__ = "0.1.0"
