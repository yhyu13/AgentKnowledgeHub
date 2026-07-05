import pytest

from tests.fakes import FakeExtractor, FakeGraph, FakeParser, FakeVectorStore


@pytest.fixture
def fake_parser() -> FakeParser:
    return FakeParser()


@pytest.fixture
def fake_vector_store() -> FakeVectorStore:
    return FakeVectorStore()


@pytest.fixture
def fake_extractor() -> FakeExtractor:
    return FakeExtractor()


@pytest.fixture
def fake_graph() -> FakeGraph:
    return FakeGraph()
