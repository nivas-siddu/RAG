import pytest

from collections_config import COLLECTIONS
from config import Settings
from ingestion.loaders import clean_markdown, load_directory
from ingestion.sources import SOURCES


@pytest.mark.parametrize("key", COLLECTIONS)
def test_every_collection_has_its_documents_committed(key):
    collection = COLLECTIONS[key]
    expected = {s.filename for s in SOURCES[key]()}
    assert expected == {d.filename for d in load_directory(collection.data_dir)}


def test_collections_do_not_share_folders():
    for attribute in ("data_dir", "index_dir"):
        assert len({getattr(c, attribute) for c in COLLECTIONS.values()}) == len(COLLECTIONS)


def test_settings_follow_the_collection():
    default = Settings(_env_file=None)
    other = Settings(_env_file=None, collection="architecture-patterns")
    assert default.collection == "kubernetes-security"
    assert other.data_dir == COLLECTIONS["architecture-patterns"].data_dir
    assert other.min_similarity == 0.40
    assert Settings(_env_file=None, min_similarity=0.7).min_similarity == 0.7


def test_clean_markdown_handles_microsoft_learn_syntax():
    raw = ':::image type="content" source="a.png":::\n> [!NOTE]\n> Keep this.'
    assert clean_markdown(raw) == "> Note:\n> Keep this."
