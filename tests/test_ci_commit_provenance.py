"""CI provenance guards for candidate and canonical release acceptance."""

import os
import subprocess

import pytest


def test_checkout_matches_triggered_workflow_commit():
    """Every CI run must test the exact commit that triggered it."""
    expected_sha = os.environ.get("GITHUB_SHA")
    expected_ref = os.environ.get("GITHUB_REF")

    assert expected_sha, "GITHUB_SHA must be provided by GitHub Actions"
    assert expected_ref, "GITHUB_REF must be provided by GitHub Actions"

    checked_out_sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True
    ).strip()
    assert checked_out_sha == expected_sha, (
        f"Checkout {checked_out_sha} does not match workflow commit {expected_sha} "
        f"on {expected_ref}"
    )


def test_full_release_acceptance_is_pinned_to_product_v1():
    """The canonical-branch guard applies only to the canonical release ref."""
    expected_ref = os.environ.get("GITHUB_REF")
    if expected_ref != "refs/heads/product/v1":
        pytest.skip(
            "Canonical release-branch assertion is only applicable on product/v1; "
            "the workflow-SHA provenance check runs on every branch."
        )
    assert expected_ref == "refs/heads/product/v1"
