"""CI provenance guard for the full M0-M7 black-box acceptance workflow."""

import os
import subprocess


def test_acceptance_checkout_matches_product_v1_commit():
    """Prevent a green acceptance run from being attributed to the wrong revision."""
    expected_sha = os.environ.get("GITHUB_SHA")
    expected_ref = os.environ.get("GITHUB_REF")

    assert expected_sha, "GITHUB_SHA must be provided by GitHub Actions"
    assert expected_ref == "refs/heads/product/v1", (
        f"Acceptance must run on product/v1, got {expected_ref!r}"
    )

    checked_out_sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True
    ).strip()
    assert checked_out_sha == expected_sha, (
        f"Checkout {checked_out_sha} does not match workflow commit {expected_sha}"
    )
