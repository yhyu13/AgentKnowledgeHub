from __future__ import annotations

import pytest


@pytest.mark.xfail(strict=True, reason="No project dependency impact analyzer exists yet")
def test_changed_plan_identifies_impacted_users_tasks_and_design_docs():
    from services.collaboration_sync import ImpactAnalyzer, KnowledgeChange

    analyzer = ImpactAnalyzer()
    change = KnowledgeChange(
        source_id="plan-combat-v3",
        new_version=4,
        changed_requirements=["combo timing window reduced to 300ms"],
    )

    impact = analyzer.find_dependents(change)

    assert {item.kind for item in impact.items} >= {"user", "task", "design_doc"}


@pytest.mark.xfail(strict=True, reason="No stale-artifact tracker exists yet")
def test_changed_plan_marks_dependent_artifacts_stale():
    from services.collaboration_sync import KnowledgeChange, StalenessTracker

    tracker = StalenessTracker()
    tracker.record_dependency(artifact_id="program-task-17", source_id="plan-combat", source_version=3)

    stale = tracker.mark_stale_for_change(KnowledgeChange(source_id="plan-combat", new_version=4))

    assert stale[0].artifact_id == "program-task-17"
    assert stale[0].stale_reason == "source_version_changed"


@pytest.mark.xfail(strict=True, reason="No notification state model exists yet")
def test_changed_plan_emits_notifications_for_impacted_collaborators():
    from services.collaboration_sync import ImpactItem, NotificationService

    service = NotificationService()
    item = ImpactItem(kind="user", id="artist-2", source_id="plan-combat", old_version=3, new_version=4)

    notifications = service.emit_change_notifications([item])

    assert notifications[0].recipient_id == "artist-2"
    assert notifications[0].status == "unread"


@pytest.mark.xfail(strict=True, reason="No acknowledgement/revalidation workflow exists yet")
def test_impacted_user_can_acknowledge_and_revalidate_against_new_version():
    from services.collaboration_sync import RevalidationWorkflow

    workflow = RevalidationWorkflow()
    workflow.create_review(artifact_id="art-task-9", source_id="plan-combat", old_version=3, new_version=4)

    result = workflow.acknowledge(user_id="artist-2", artifact_id="art-task-9", decision="requires_update")

    assert result.status == "acknowledged"
    assert result.decision == "requires_update"
