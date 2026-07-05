from __future__ import annotations

import json

import pytest

from services.cdc_processor import CDCProcessor


def test_from_filesystem_event_maps_known_and_unknown_operations():
    created = CDCProcessor.from_filesystem_event("created", "plan.md")
    modified = CDCProcessor.from_filesystem_event("modified", "plan.md")
    deleted = CDCProcessor.from_filesystem_event("deleted", "plan.md")
    unknown = CDCProcessor.from_filesystem_event("renamed", "plan.md")

    assert created.operation == "INSERT"
    assert modified.operation == "UPDATE"
    assert deleted.operation == "DELETE"
    assert unknown.operation == "UPDATE"


def test_from_filesystem_event_preserves_before_and_after_content():
    event = CDCProcessor.from_filesystem_event(
        "modified",
        "plan.md",
        content_before="old requirement",
        content_after="new requirement",
    )

    assert event.source_type == "filesystem"
    assert event.resource_path == "plan.md"
    assert event.before == {"content": "old requirement"}
    assert event.after == {"content": "new requirement"}


def test_from_kafka_message_normalizes_debezium_like_payload():
    payload = {
        "id": "evt-1",
        "op": "update",
        "source": {"table": "design_docs"},
        "before": {"content": "old"},
        "after": {"content": "new"},
        "ts_ms": 1000,
    }

    event = CDCProcessor.from_kafka_message(json.dumps(payload).encode("utf-8"))

    assert event.event_id == "evt-1"
    assert event.source_type == "database"
    assert event.operation == "UPDATE"
    assert event.resource_path == "design_docs"
    assert event.timestamp == 1
    assert event.before == {"content": "old"}
    assert event.after == {"content": "new"}


def test_compute_diff_reports_unique_added_and_removed_lines():
    diff = CDCProcessor.compute_diff(
        before="same\nduplicate\nduplicate\nremoved",
        after="same\nduplicate\nadded\nadded",
    )

    assert diff["added_lines"] == ["added"]
    assert diff["removed_lines"] == ["removed"]
    assert diff["added_count"] == 1
    assert diff["removed_count"] == 1
    assert diff["change_ratio"] == 0.25
    assert diff["is_major_change"] is False


def test_compute_diff_does_not_treat_line_reordering_as_change():
    diff = CDCProcessor.compute_diff(before="a\nb\nc", after="c\nb\na")

    assert diff["added_count"] == 0
    assert diff["removed_count"] == 0
    assert diff["change_ratio"] == 0


@pytest.mark.parametrize(
    ("before", "after", "expected_major"),
    [
        ("", "", False),
        ("a\nb", "a\nb", False),
        ("a\nb", "x\ny", True),
    ],
)
def test_compute_diff_edge_cases(before, after, expected_major):
    diff = CDCProcessor.compute_diff(before=before, after=after)

    assert diff["is_major_change"] is expected_major


@pytest.mark.asyncio
async def test_process_event_update_with_full_before_after_sets_diff_and_version():
    processor = CDCProcessor()
    event = CDCProcessor.from_filesystem_event(
        "modified",
        "plan.md",
        content_before="old",
        content_after="new",
    )

    result = await processor.process_event(event)

    assert result.success is True
    assert result.version == 1
    assert event.diff is not None
    assert event.diff["added_lines"] == ["new"]
    assert event.diff["removed_lines"] == ["old"]
    assert result.chunks_affected == 1


@pytest.mark.asyncio
async def test_process_event_update_without_before_or_after_only_versions_event():
    processor = CDCProcessor()
    event = CDCProcessor.from_filesystem_event("modified", "plan.md")

    result = await processor.process_event(event)

    assert result.success is True
    assert result.version == 1
    assert event.diff is None
    assert result.chunks_affected == 0
    assert result.entities_affected == 0


@pytest.mark.asyncio
async def test_process_event_insert_delete_and_stats_history():
    processor = CDCProcessor()
    insert_event = CDCProcessor.from_filesystem_event("created", "plan.md")
    delete_event = CDCProcessor.from_filesystem_event("deleted", "plan.md")

    insert_result = await processor.process_event(insert_event)
    delete_result = await processor.process_event(delete_event)
    stats = processor.get_stats()
    history = processor.get_event_history("plan.md")

    assert insert_result.version == 1
    assert insert_result.chunks_affected == 1
    assert insert_result.entities_affected == 1
    assert delete_result.version == 2
    assert delete_result.chunks_affected == -1
    assert delete_result.entities_affected == -1
    assert stats["total_events_processed"] == 2
    assert stats["tracked_resources"] == 1
    assert stats["versions"] == {"plan.md": 2}
    assert history == [insert_event, delete_event]


@pytest.mark.asyncio
async def test_process_batch_processes_events_sequentially():
    processor = CDCProcessor()
    events = [
        CDCProcessor.from_filesystem_event("created", "a.md"),
        CDCProcessor.from_filesystem_event("created", "b.md"),
    ]

    results = await processor.process_batch(events)

    assert [result.version for result in results] == [1, 1]
    assert processor.get_stats()["total_events_processed"] == 2
