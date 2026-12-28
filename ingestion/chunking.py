"""Recursive, token-aware text splitting with overlap and section tracking."""

import re
from collections.abc import Callable
from dataclasses import dataclass

from ingestion.loaders import Document

TokenCounter = Callable[[str], int]

# Coarsest boundary first. Each pattern matches the position *after* a separator,
# so splitting never loses characters.
_BOUNDARIES = [r"(?<=\n\n)", r"(?<=\n)", r"(?<=[.!?;] )", r"(?<= )"]


def approx_tokens(text: str) -> int:
    """Tokenizer-free estimate, used where the model's tokenizer is not available."""
    return len(re.findall(r"\w+|[^\w\s]", text))


def recursive_split(text: str, max_tokens: int, count: TokenCounter,
                    boundaries: list[str] = _BOUNDARIES) -> list[str]:
    """Split into pieces of at most `max_tokens`; ''.join(pieces) == text."""
    if not text:
        return []
    if count(text) <= max_tokens:
        return [text]
    if not boundaries:  # one unbroken string (hash, base64 blob): halve it
        middle = len(text) // 2
        if middle == 0:
            return [text]
        return (recursive_split(text[:middle], max_tokens, count, [])
                + recursive_split(text[middle:], max_tokens, count, []))
    parts = [p for p in re.split(boundaries[0], text) if p]
    pieces: list[str] = []
    for part in parts:
        pieces.extend(recursive_split(part, max_tokens, count, boundaries[1:]))
    return pieces


@dataclass
class _Atom:
    text: str
    tokens: int
    section: int


def pack(atoms: list[_Atom], chunk_size: int, overlap: int,
         soft_min: int | None = None) -> list[list[_Atom]]:
    """Greedily group atoms up to `chunk_size`, repeating up to `overlap` tokens between groups.

    Once a group holds `soft_min` tokens it also ends at the next section boundary.
    """
    groups: list[list[_Atom]] = []
    current: list[_Atom] = []
    size = 0
    fresh = 0  # atoms in `current` that are not overlap from the previous group
    for atom in atoms:
        new_section = bool(current) and atom.section != current[-1].section
        at_boundary = soft_min is not None and size >= soft_min and new_section
        if fresh and (size + atom.tokens > chunk_size or at_boundary):
            groups.append(current)
            tail: list[_Atom] = []
            tail_size = 0
            for previous in reversed(current):
                if tail_size + previous.tokens > overlap:
                    break
                tail.insert(0, previous)
                tail_size += previous.tokens
            current, size, fresh = tail, tail_size, 0
            while current and size + atom.tokens > chunk_size:
                size -= current.pop(0).tokens
        current.append(atom)
        size += atom.tokens
        fresh += 1
    if fresh:
        groups.append(current)
    return groups


def split_text(text: str, chunk_size: int, overlap: int,
               count: TokenCounter = approx_tokens) -> list[str]:
    piece_size = max(1, min(chunk_size, overlap // 2 or chunk_size))
    atoms = [_Atom(p, count(p), 0) for p in recursive_split(text, piece_size, count)]
    return ["".join(a.text for a in group).strip() for group in pack(atoms, chunk_size, overlap)]


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    title: str
    filename: str
    url: str
    section: str
    anchor: str
    page: int | None
    text: str
    tokens: int


def chunk_document(document: Document, chunk_size: int, overlap: int,
                   count: TokenCounter = approx_tokens) -> list[Chunk]:
    piece_size = max(1, min(chunk_size, overlap // 2 or chunk_size))
    atoms: list[_Atom] = []
    for index, section in enumerate(document.sections):
        body = section.text + "\n\n"
        atoms.extend(_Atom(p, count(p), index) for p in recursive_split(body, piece_size, count))

    chunks = []
    groups = pack(atoms, chunk_size, overlap, soft_min=int(chunk_size * 0.89))
    for number, group in enumerate(groups):
        # Cite the section that contributes the most text, not just the first one touched.
        weight: dict[int, int] = {}
        for atom in group:
            weight[atom.section] = weight.get(atom.section, 0) + atom.tokens
        main = document.sections[max(weight, key=weight.get)]
        text = "".join(a.text for a in group).strip()
        if not text:
            continue
        chunks.append(Chunk(
            chunk_id=f"{document.doc_id}:{number}", doc_id=document.doc_id,
            title=document.title, filename=document.filename, url=document.url,
            section=main.path, anchor=main.anchor, page=main.page,
            text=text, tokens=count(text),
        ))
    return chunks
