import pytest

from ingestion.chunking import approx_tokens, chunk_document, recursive_split, split_text
from ingestion.loaders import Document, Section, clean_markdown, split_sections

TEXT = "\n\n".join(f"Paragraph {i}. " + "alpha beta gamma delta. " * 12 for i in range(40))


def test_recursive_split_is_lossless_and_bounded():
    pieces = recursive_split(TEXT, 50, approx_tokens)
    assert "".join(pieces) == TEXT
    assert max(approx_tokens(p) for p in pieces) <= 50


def test_unbroken_string_is_still_split():
    blob = "x" * 1000
    pieces = recursive_split(blob, 10, len)
    assert "".join(pieces) == blob
    assert max(map(len, pieces)) <= 10


def test_chunks_respect_size_and_overlap():
    chunks = split_text(TEXT, chunk_size=300, overlap=60)
    assert len(chunks) > 1
    assert all(approx_tokens(c) <= 300 for c in chunks)
    for left, right in zip(chunks, chunks[1:]):
        assert right[:40] in left, "each chunk should start with the tail of the previous one"


def test_short_and_empty_input():
    assert split_text("short", 100, 10) == ["short"]
    assert split_text("", 100, 10) == []


def test_zero_overlap_repeats_nothing():
    chunks = split_text(TEXT, chunk_size=300, overlap=0)
    assert sum(approx_tokens(c) for c in chunks) == approx_tokens(TEXT)


def test_chunk_document_tracks_section_and_page():
    document = Document("d", "Doc", "d.pdf", sections=[
        Section("one " * 100, path="Doc", page=1),
        Section("two " * 100, path="Doc", page=2),
    ])
    chunks = chunk_document(document, chunk_size=120, overlap=20)
    assert chunks[0].page == 1
    assert chunks[-1].page == 2
    assert len({c.chunk_id for c in chunks}) == len(chunks)


def test_headings_build_breadcrumbs_and_ignore_code_fences():
    markdown = "intro\n\n## A {#custom}\n\n```bash\n# not a heading\n```\n\n### B\n\nbody"
    sections = split_sections(markdown, "T")
    assert [s.path for s in sections] == ["T", "T > A", "T > A > B"]
    assert sections[1].anchor == "custom"


@pytest.mark.parametrize("raw, expected", [
    ('A {{< glossary_tooltip text="Pod" term_id="pod" >}} runs.', "A Pod runs."),
    ('A {{< glossary_tooltip term_id="pod" >}} runs.', "A pod runs."),
    ("{{< note >}}\nBe careful.\n{{< /note >}}", "Be careful."),
    ("See [the docs](/docs/x/).<!-- hidden -->", "See the docs."),
])
def test_clean_markdown(raw, expected):
    assert clean_markdown(raw) == expected
