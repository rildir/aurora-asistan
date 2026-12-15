"""Cut the documents into passages, one per heading.

A passage is what gets searched and what gets shown as proof. These documents are short rules
under clear headings, so the heading is the natural cut. Each passage carries its document's
title, because "İptal" alone does not say what is being cancelled.
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Chunk:
    doc: str  # the file name without .md
    title: str  # the document's title
    section: str  # the heading this passage sits under
    text: str

    @property
    def searchable(self) -> str:
        return f"{self.title}. {self.section}. {self.text}"


def split(doc: str, markdown: str) -> list[Chunk]:
    title, section = doc, ""
    lines: list[str] = []
    chunks: list[Chunk] = []

    def close() -> None:
        text = " ".join(" ".join(lines).split())
        if section and text:
            chunks.append(Chunk(doc, title, section, text))

    for line in markdown.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            close()
            section, lines = line[3:].strip(), []
        else:
            lines.append(line)
    close()
    return chunks


def load(folder: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(folder.glob("*.md")):
        if path.name.lower() != "readme.md":
            chunks += split(path.stem, path.read_text(encoding="utf-8"))
    return chunks
