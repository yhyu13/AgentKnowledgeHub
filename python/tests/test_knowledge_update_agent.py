from __future__ import annotations

import pytest

from agents.knowledge_update_agent import ChangeType, DocumentChange, KnowledgeUpdateAgent
from tests.fakes import FakeParser, doc_id_for


def test_compute_hash_returns_empty_string_for_missing_file(tmp_path):
    missing_file = str(tmp_path / "missing.txt")

    assert KnowledgeUpdateAgent._compute_hash(missing_file) == ""


def test_detect_changes_tracks_created_modified_and_deleted_files(tmp_path):
    file_path = tmp_path / "plan.txt"
    file_path.write_text("version 1", encoding="utf-8")
    file_name = str(file_path)
    agent = KnowledgeUpdateAgent()

    created = agent.detect_changes([file_name])
    unchanged = agent.detect_changes([file_name])
    file_path.write_text("version 2", encoding="utf-8")
    modified = agent.detect_changes([file_name])
    deleted = agent.detect_changes([])

    assert [change.change_type for change in created] == [ChangeType.CREATED]
    assert unchanged == []
    assert [change.change_type for change in modified] == [ChangeType.MODIFIED]
    assert modified[0].old_hash
    assert modified[0].new_hash
    assert modified[0].old_hash != modified[0].new_hash
    assert [change.change_type for change in deleted] == [ChangeType.DELETED]
    assert deleted[0].file_path == file_name


@pytest.mark.asyncio
async def test_create_returns_success_with_zero_counts_without_parser():
    agent = KnowledgeUpdateAgent()
    change = DocumentChange(file_path="plan.txt", change_type=ChangeType.CREATED)

    result = await agent.process_change(change)

    assert result.success is True
    assert result.vectors_added == 0
    assert result.entities_added == 0
    assert result.relations_added == 0


@pytest.mark.asyncio
async def test_process_created_file_adds_vectors_and_graph_entities(
    fake_parser,
    fake_vector_store,
    fake_extractor,
    fake_graph,
):
    agent = KnowledgeUpdateAgent(
        doc_parser=fake_parser,
        knowledge_extractor=fake_extractor,
        vector_store=fake_vector_store,
        knowledge_graph=fake_graph,
    )
    change = DocumentChange(file_path="plan.txt", change_type=ChangeType.CREATED)

    result = await agent.process_change(change)

    assert result.success is True
    assert result.vectors_added == 1
    assert result.entities_added == 1
    assert result.relations_added == 0
    assert fake_parser.parsed[0].file_path == "plan.txt"
    assert len(fake_vector_store.added_batches) == 1
    assert len(fake_graph.upserted_entities) == 1
    assert fake_graph.upserted_entities[0][1] == 1


@pytest.mark.asyncio
async def test_process_modified_file_deletes_expected_doc_id_before_readding(
    fake_parser,
    fake_vector_store,
):
    agent = KnowledgeUpdateAgent(
        doc_parser=fake_parser,
        vector_store=fake_vector_store,
    )
    file_path = "plan.txt"
    change = DocumentChange(file_path=file_path, change_type=ChangeType.MODIFIED)

    result = await agent.process_change(change)

    assert result.success is True
    assert result.vectors_deleted == 2
    assert result.vectors_added == 1
    assert fake_vector_store.deleted_doc_ids == [doc_id_for(file_path)]
    assert len(fake_vector_store.added_batches) == 1


@pytest.mark.asyncio
async def test_process_deleted_file_skips_missing_services_independently(fake_vector_store):
    agent = KnowledgeUpdateAgent(vector_store=fake_vector_store, knowledge_graph=None)
    file_path = "plan.txt"
    change = DocumentChange(file_path=file_path, change_type=ChangeType.DELETED)

    result = await agent.process_change(change)

    assert result.success is True
    assert result.vectors_deleted == 2
    assert fake_vector_store.deleted_doc_ids == [doc_id_for(file_path)]


@pytest.mark.asyncio
async def test_process_deleted_file_removes_graph_source_when_graph_exists(fake_graph):
    agent = KnowledgeUpdateAgent(vector_store=None, knowledge_graph=fake_graph)
    file_path = "plan.txt"
    change = DocumentChange(file_path=file_path, change_type=ChangeType.DELETED)

    result = await agent.process_change(change)

    assert result.success is True
    assert result.vectors_deleted == 0
    assert fake_graph.deleted_sources == [file_path]


@pytest.mark.asyncio
async def test_process_change_captures_handler_exceptions():
    file_path = "broken.txt"
    agent = KnowledgeUpdateAgent(doc_parser=FakeParser(fail_on={file_path}))
    change = DocumentChange(file_path=file_path, change_type=ChangeType.CREATED)

    result = await agent.process_change(change)

    assert result.success is False
    assert "parse failed" in result.error


@pytest.mark.asyncio
async def test_process_batch_returns_results_for_successes_and_failures(fake_vector_store):
    bad_file = "bad.txt"
    agent = KnowledgeUpdateAgent(
        doc_parser=FakeParser(fail_on={bad_file}),
        vector_store=fake_vector_store,
    )
    changes = [
        DocumentChange(file_path="good.txt", change_type=ChangeType.CREATED),
        DocumentChange(file_path=bad_file, change_type=ChangeType.CREATED),
    ]

    results = await agent.process_batch(changes)

    assert len(results) == 2
    assert results[0].success is True
    assert results[0].vectors_added == 1
    assert results[1].success is False
    assert "parse failed" in results[1].error
    assert len(fake_vector_store.added_batches) == 1


@pytest.mark.asyncio
async def test_detect_changes_to_process_batch_flow(tmp_path, fake_vector_store):
    file_path = tmp_path / "plan.txt"
    file_path.write_text("draft", encoding="utf-8")
    agent = KnowledgeUpdateAgent(
        doc_parser=FakeParser(),
        vector_store=fake_vector_store,
    )

    changes = agent.detect_changes([str(file_path)])
    results = await agent.process_batch(changes)

    assert [change.change_type for change in changes] == [ChangeType.CREATED]
    assert len(results) == 1
    assert results[0].success is True
    assert results[0].vectors_added == 1
