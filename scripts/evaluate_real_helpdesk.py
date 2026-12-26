"""Evaluate retrieval on held-out real support cases from Mendeley v3.

The raw masked records are downloaded at run time and are never written into
the repository. The test split is chronological and exact/near-duplicate
reporter requests are kept in one partition. Metrics are proxies based on the
source ticket's structured labels; they do not score generated answer quality.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
MIRROR_COMMIT = "bedf7676d8611877f7c401462abe467a9c33bc67"
MIRROR_BASE = (
    "https://huggingface.co/datasets/tasksource/help-desk-tickets/resolve/"
    f"{MIRROR_COMMIT}"
)
SOURCE_DOI = "10.17632/btm76zndnt.3"
DUPLICATE_THRESHOLD = 0.90


def normalize_id(value: str | None) -> str:
    """Normalize CSV numeric identifiers such as ``1004364.0``."""
    value = (value or "").strip()
    if not value or value.casefold() in {"nan", "null", "none"}:
        return ""
    try:
        numeric = float(value)
        if math.isfinite(numeric) and numeric.is_integer():
            return str(int(numeric))
    except ValueError:
        pass
    return value


def _is_private(value: str | None) -> bool:
    return (value or "").strip().casefold() in {"1", "1.0", "true", "yes", "y"}


def _parse_datetime(value: str | None) -> datetime | None:
    text = (value or "").strip()
    if not text or text.casefold() in {"nan", "null", "none"}:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def download_source_file(filename: str, cache_dir: Path) -> Path:
    """Download one file from an immutable mirror commit into ignored cache."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    destination = cache_dir / filename
    if destination.exists() and destination.stat().st_size:
        return destination

    request = urllib.request.Request(
        f"{MIRROR_BASE}/{filename}",
        headers={"User-Agent": "agentic-workflow-desk-real-data-evaluation/1.0"},
    )
    temporary = destination.with_suffix(destination.suffix + ".part")
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            with temporary.open("wb") as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return destination


def load_ticket_records(issues_path: Path, utterances_path: Path) -> list[dict]:
    """Join source issues to public reporter/support utterances by issue ID."""
    issues = {}
    for row in _read_csv(issues_path):
        issue_id = normalize_id(row.get("id"))
        if issue_id:
            issues[issue_id] = row

    comments: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in _read_csv(utterances_path):
        issue_id = normalize_id(row.get("issueid"))
        if issue_id and not _is_private(row.get("is_private")):
            comments[issue_id].append(row)

    records = []
    for issue_id, rows in comments.items():
        issue = issues.get(issue_id)
        if issue is None:
            continue
        rows.sort(
            key=lambda row: (
                _parse_datetime(row.get("created")) or datetime.max.replace(tzinfo=timezone.utc),
                normalize_id(row.get("comment_seq")),
                normalize_id(row.get("utr_seq")),
            )
        )
        reporter = [
            (row.get("actionbody") or "").strip()
            for row in rows
            if (row.get("author_role") or "").strip().casefold() == "reporter"
            and (row.get("actionbody") or "").strip()
        ]
        support = [
            (row.get("actionbody") or "").strip()
            for row in rows
            if (row.get("author_role") or "").strip().casefold() != "reporter"
            and (row.get("actionbody") or "").strip()
        ]
        created = _parse_datetime(issue.get("issue_created"))
        resolved = _parse_datetime(issue.get("issue_resolution_date"))
        issue_type = (issue.get("issue_type") or "").strip()
        priority = (issue.get("issue_priority") or "").strip()
        resolution = (issue.get("issue_resolution") or "").strip()
        if not reporter or not support or not created or not resolved:
            continue
        if not issue_type or not priority or not resolution:
            continue
        records.append(
            {
                "issue_id": issue_id,
                "created": created,
                "resolved": resolved,
                "query": "\n".join(reporter[:3])[:4000],
                "answer_evidence": "\n".join(support)[:12000],
                "issue_type": issue_type,
                "priority": priority,
                "resolution": resolution,
            }
        )
    return records


def _shingles(text: str) -> set[str]:
    normalized = " ".join(text.casefold().split())
    if len(normalized) < 5:
        return {normalized} if normalized else set()
    return {normalized[index : index + 5] for index in range(len(normalized) - 4)}


def duplicate_groups(records: list[dict], threshold: float = DUPLICATE_THRESHOLD) -> list[list[int]]:
    """Group exact or very similar reporter text with 5-character Jaccard shingles."""
    if not 0 < threshold <= 1:
        raise ValueError("duplicate threshold must be in (0, 1]")
    parent = list(range(len(records)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    shingles = [_shingles(record["query"]) for record in records]
    for left in range(len(records)):
        if not shingles[left]:
            continue
        for right in range(left + 1, len(records)):
            if not shingles[right]:
                continue
            intersection = len(shingles[left] & shingles[right])
            union_size = len(shingles[left] | shingles[right])
            if union_size and intersection / union_size >= threshold:
                union(left, right)

    groups: dict[int, list[int]] = defaultdict(list)
    for index in range(len(records)):
        groups[find(index)].append(index)
    return list(groups.values())


def chronological_split(
    records: list[dict], train_fraction: float = 0.8, threshold: float = DUPLICATE_THRESHOLD
) -> tuple[list[dict], list[dict], datetime, int]:
    """Create an out-of-time split without splitting near-duplicate query groups."""
    if not 0 < train_fraction < 1:
        raise ValueError("train_fraction must be between 0 and 1")
    if len(records) < 3:
        raise ValueError("at least three eligible ticket records are required")
    ordered = sorted(record["created"] for record in records)
    cutoff = ordered[min(len(ordered) - 1, int(len(ordered) * train_fraction))]
    groups = duplicate_groups(records, threshold)
    train, test = [], []
    for group in groups:
        members = [records[index] for index in group]
        later = [record for record in members if record["created"] >= cutoff]
        if later:
            # One representative per duplicate group keeps repeated wording from
            # dominating the held-out metrics. All copies stay out of training.
            test.append(min(later, key=lambda record: (record["created"], record["issue_id"])))
            continue
        prior_and_resolved = [
            record for record in members
            if record["created"] < cutoff and record["resolved"] <= cutoff
        ]
        if prior_and_resolved:
            train.append(
                min(prior_and_resolved, key=lambda record: (record["created"], record["issue_id"]))
            )
    if not train or not test:
        raise ValueError(
            f"time/duplicate split produced train={len(train)} and test={len(test)} cases; "
            "inspect source coverage or adjust the split"
        )
    return train, test, cutoff, len(groups)


def score_retrieval(
    test_records: list[dict],
    training_records: list[dict],
    retrieve_fn: Callable[[str, int], Iterable],
    k: int = 3,
) -> dict:
    """Score historical analog retrieval and nearest-case label predictions."""
    if k < 1:
        raise ValueError("k must be at least 1")
    if not test_records or not training_records:
        raise ValueError("training and test records must both be non-empty")

    recalls, reciprocal_ranks, hit_rates, relevant_counts = [], [], [], []
    type_correct, priority_correct, resolution_correct = [], [], []
    majority_correct: dict[str, list[bool]] = {
        "issue_type": [], "priority": [], "resolution": []
    }
    majority_labels = {
        field: Counter(record[field] for record in training_records).most_common(1)[0][0]
        for field in majority_correct
    }
    no_analog = 0
    for case in test_records:
        retrieved = list(retrieve_fn(case["query"], k))[:k]
        metadata = [document.metadata for document in retrieved]
        relevant_ids = {
            candidate["issue_id"]
            for candidate in training_records
            if candidate["issue_type"] == case["issue_type"]
            and candidate["resolution"] == case["resolution"]
        }
        if not relevant_ids:
            no_analog += 1
        found_ids = [item.get("issue_id") for item in metadata]
        hits = set(found_ids) & relevant_ids
        recalls.append(len(hits) / len(relevant_ids) if relevant_ids else 0.0)
        hit_rates.append(bool(hits))
        relevant_counts.append(len(relevant_ids))
        first_rank = next(
            (rank for rank, issue_id in enumerate(found_ids, start=1) if issue_id in relevant_ids),
            None,
        )
        reciprocal_ranks.append(1 / first_rank if first_rank else 0.0)
        if metadata:
            nearest = metadata[0]
            type_correct.append(nearest.get("issue_type") == case["issue_type"])
            priority_correct.append(nearest.get("priority") == case["priority"])
            resolution_correct.append(nearest.get("resolution") == case["resolution"])
        for field in majority_correct:
            majority_correct[field].append(majority_labels[field] == case[field])

    return {
        "query_count": len(test_records),
        "recall_at_k": statistics.mean(recalls),
        "hit_rate_at_k": statistics.mean(hit_rates),
        "mrr_at_k": statistics.mean(reciprocal_ranks),
        "mean_relevant_training_cases": statistics.mean(relevant_counts),
        "issue_type_accuracy_at_1": statistics.mean(type_correct),
        "priority_accuracy_at_1": statistics.mean(priority_correct),
        "resolution_accuracy_at_1": statistics.mean(resolution_correct),
        "majority_baseline_accuracy_at_1": {
            field: statistics.mean(values) for field, values in majority_correct.items()
        },
        "training_majority_labels": majority_labels,
        "queries_without_same_type_and_resolution_in_training": no_analog,
        "no_historical_analog_rate": no_analog / len(test_records),
    }


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def run_evaluation(
    issues_path: Path,
    utterances_path: Path,
    k: int = 3,
    train_fraction: float = 0.8,
    duplicate_threshold: float = DUPLICATE_THRESHOLD,
) -> dict:
    """Build a train-only Chroma index and score real held-out ticket queries."""
    from langchain_chroma import Chroma
    from src.ingest import get_embeddings

    records = load_ticket_records(issues_path, utterances_path)
    train, test, cutoff, group_count = chronological_split(
        records, train_fraction=train_fraction, threshold=duplicate_threshold
    )
    store = Chroma(
        collection_name=f"real_helpdesk_eval_{uuid4().hex}",
        embedding_function=get_embeddings(),
    )
    store.add_texts(
        texts=[record["answer_evidence"] for record in train],
        metadatas=[
            {
                "issue_id": record["issue_id"],
                "issue_type": record["issue_type"],
                "priority": record["priority"],
                "resolution": record["resolution"],
            }
            for record in train
        ],
        ids=[record["issue_id"] for record in train],
    )
    durations_ms = []

    def timed_retrieve(query: str, count: int):
        started = time.perf_counter()
        result = store.similarity_search(query, k=count)
        durations_ms.append((time.perf_counter() - started) * 1000)
        return result

    metrics = score_retrieval(test, train, timed_retrieve, k=k)
    metrics["k"] = k
    metrics["latency_ms_p50"] = _percentile(durations_ms, 0.50)
    metrics["latency_ms_p95"] = _percentile(durations_ms, 0.95)
    metrics["latency_scope"] = "warm Chroma retrieval only; excludes startup and LLM generation"
    label_fields = ("issue_type", "priority", "resolution")

    def label_counts(cases: list[dict]) -> dict[str, dict[str, int]]:
        return {
            field: dict(sorted(Counter(record[field] for record in cases).items()))
            for field in label_fields
        }

    return {
        "dataset": {
            "title": "Help Desk Tickets",
            "author": "Mohammad Abdellatif",
            "version": 3,
            "doi": SOURCE_DOI,
            "license": "CC BY 4.0",
            "source_period": "2007-01 through 2023-03",
            "mirror_commit": MIRROR_COMMIT,
            "mirror": "tasksource/help-desk-tickets (files copied unchanged from Mendeley v3)",
            "raw_records_committed": False,
        },
        "split": {
            "method": "chronological; training tickets resolved on/before cutoff; held-out queries created at/after cutoff",
            "cutoff_utc": cutoff.isoformat(),
            "near_duplicate_method": "5-character shingle Jaccard, grouped at configured threshold",
            "near_duplicate_threshold": duplicate_threshold,
            "eligible_ticket_count": len(records),
            "near_duplicate_group_count": group_count,
            "duplicate_ticket_rows_collapsed": len(records) - group_count,
            "training_ticket_count": len(train),
            "heldout_query_count": len(test),
            "training_label_counts": label_counts(train),
            "heldout_label_counts": label_counts(test),
            "pre_cutoff_groups_without_resolved_training_example": max(
                0, group_count - len(train) - len(test)
            ),
        },
        "metrics": metrics,
        "interpretation": {
            "relevance": "same source issue_type and issue_resolution among earlier indexed cases",
            "recall_limit": "recall_at_k is the share of all matching earlier cases found; hit_rate_at_k indicates whether any matching case was retrieved",
            "issue_type_limit": "issue_type is a ticket/work-item type, not the seven-class issue category described in the user's proposal",
            "answer_quality": "not measured; metadata labels do not establish answer correctness or groundedness",
            "no_answer_limit": "no_historical_analog_rate measures unseen type/resolution pairs, not agent abstention behavior",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "data" / "real_helpdesk_cache")
    parser.add_argument("--issues-csv", type=Path)
    parser.add_argument("--utterances-csv", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--train-fraction", type=float, default=0.8)
    parser.add_argument("--duplicate-threshold", type=float, default=DUPLICATE_THRESHOLD)
    args = parser.parse_args()
    if args.k < 1:
        parser.error("--k must be at least 1")

    issues_path = args.issues_csv or download_source_file("issues.csv", args.cache_dir)
    utterances_path = args.utterances_csv or download_source_file("sample_utterances.csv", args.cache_dir)
    report = run_evaluation(
        issues_path,
        utterances_path,
        k=args.k,
        train_fraction=args.train_fraction,
        duplicate_threshold=args.duplicate_threshold,
    )
    serialized = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)


if __name__ == "__main__":
    main()

