"""Locate literal citations in the extracted source without changing the output schema."""

from bisect import bisect_right
from dataclasses import dataclass
import re

from .ingest import SourceDocument, SourcePage
from .security import has_embedded_secret, safe_filename


_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_SECTION = re.compile(
    r"^(?:(?:Section|Secci[oó]n)\s+(?:\d[\d.]*|[IVXLCDM]+)|"
    r"(?:Annex|Anexo|Appendix|Ap[eé]ndice)\s+[A-Z0-9][\d.]*)\b(?:\s*[:–—-]?\s+.{1,100})?$", re.I
)


@dataclass(frozen=True)
class _IndexedPage:
    number: int | None
    text: str
    headings: tuple[str | None, ...]
    heading_offsets: tuple[int, ...]


class EvidenceIndex:
    """Match a quote within the source page; repeated text can have multiple locations."""

    def __init__(self, source: SourceDocument) -> None:
        self.filename = safe_filename(source.path.name)
        self.pages = []
        section = None
        for page in source.pages or (SourcePage(None, source.text),):
            body = []
            headings = [section]
            offsets = [0]
            offset = 0
            for raw_line in page.text.splitlines():
                line = " ".join(raw_line.split())
                if not line:
                    continue
                match = _HEADING.match(raw_line)
                if match or _SECTION.fullmatch(line):
                    candidate = " ".join(match[1].split()) if match else line
                    section = candidate[:160] if not has_embedded_secret(candidate) else None
                    headings.append(section)
                    offsets.append(offset)
                body.append(line)
                offset += len(line) + 1
            if body:
                self.pages.append(_IndexedPage(page.number, " ".join(body), tuple(headings), tuple(offsets)))

    def locate(self, quote: str) -> list[dict[str, str | int | None]]:
        needle = " ".join(quote.split())
        if not needle or has_embedded_secret(needle):
            return []
        pattern = re.compile(
            (r"(?<!\w)" if needle[0].isalnum() else "") + re.escape(needle)
            + (r"(?!\w)" if needle[-1].isalnum() else "")
        )
        locations: dict[tuple[int | None, str | None], None] = {}
        for page in self.pages:
            for match in pattern.finditer(page.text):
                section = page.headings[bisect_right(page.heading_offsets, match.start()) - 1]
                locations.setdefault((page.number, section))
        return [
            {"file": self.filename, "page": page, "section": section}
            for page, section in locations
        ]
