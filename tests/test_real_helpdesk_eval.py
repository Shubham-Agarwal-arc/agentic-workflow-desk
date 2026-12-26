from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from scripts.evaluate_real_helpdesk import (
    chronological_split,
    normalize_id,
    score_retrieval,
)


def _case(issue_id, day, query, issue_type="Ticket", priority="Medium", resolution="Done"):
    created = datetime(2022, 1, 1, tzinfo=timezone.utc) + timedelta(days=day)
    return {
        "issue_id": issue_id,
        "created": created,
        "resolved": created + timedelta(hours=2),
        "query": query,
        "answer_evidence": f"staff resolution for {issue_id}",
        "issue_type": issue_type,
        "priority": priority,
        "resolution": resolution,
    }


def test_normalize_id_handles_csv_float_identifiers():
    assert normalize_id("1004364.0") == "1004364"
    assert normalize_id("INC-0042") == "INC-0042"
    assert normalize_id("NaN") == ""


def test_chronological_split_keeps_near_duplicates_in_one_partition():
    records = [
        _case("1", 1, "The vpn client fails to connect from my laptop"),
        _case("2", 2, "The vpn client fails to connect from my laptop"),
        _case("3", 3, "Need help with the printer queue at my office"),
        _case("4", 4, "Please help install the accounting software package"),
        _case("5", 5, "Please help install the accounting software package."),
    ]
    train, test, cutoff, group_count = chronological_split(records, train_fraction=0.6)

    train_ids = {record["issue_id"] for record in train}
    test_ids = {record["issue_id"] for record in test}
    assert train_ids.isdisjoint(test_ids)
    assert cutoff is not None
    assert group_count < len(records)
    assert not train_ids.intersection({"4", "5"})
    assert len(test_ids.intersection({"4", "5"})) == 1


def test_scoring_uses_real_case_metadata_contract():
    training = [
        _case("prior-1", 1, "vpn cannot connect", priority="High"),
        _case("prior-2", 2, "vpn drops", priority="High"),
        _case("prior-3", 3, "printer queue", issue_type="Service", resolution="Duplicate"),
    ]
    test = [_case("heldout", 10, "vpn connection keeps failing", priority="High")]
    returned = ["prior-2", "prior-3", "prior-1"]

    def retrieve(query, k):
        by_id = {record["issue_id"]: record for record in training}
        return [SimpleNamespace(metadata=by_id[issue_id]) for issue_id in returned[:k]]

    result = score_retrieval(test, training, retrieve, k=3)

    assert result["query_count"] == 1
    assert result["recall_at_k"] == pytest.approx(1.0)
    assert result["hit_rate_at_k"] == pytest.approx(1.0)
    assert result["mrr_at_k"] == pytest.approx(1.0)
    assert result["mean_relevant_training_cases"] == pytest.approx(2.0)
    assert result["issue_type_accuracy_at_1"] == 1.0
    assert result["priority_accuracy_at_1"] == 1.0
    assert result["resolution_accuracy_at_1"] == 1.0
    assert result["majority_baseline_accuracy_at_1"] == {
        "issue_type": 1.0,
        "priority": 1.0,
        "resolution": 1.0,
    }


def test_scoring_marks_unseen_outcome_pair_without_claiming_abstention():
    training = [_case("prior", 1, "vpn cannot connect")]
    test = [_case("heldout", 10, "new request", issue_type="Deployment", resolution="Won't Do")]

    def retrieve(query, k):
        return [SimpleNamespace(metadata=training[0])]

    result = score_retrieval(test, training, retrieve, k=3)
    assert result["recall_at_k"] == 0.0
    assert result["hit_rate_at_k"] == 0.0
    assert result["mrr_at_k"] == 0.0
    assert result["queries_without_same_type_and_resolution_in_training"] == 1
    assert result["majority_baseline_accuracy_at_1"]["issue_type"] == 0.0


