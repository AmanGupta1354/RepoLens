"""Joins everything the review found, and turns it into one JSON object for the page."""

from dataclasses import asdict

from repolens.review.evidence import is_real, merge
from repolens.review.finding import Finding, as_dict
from repolens.review.reviewer import Review
from repolens.review.scanners import ScannerReport


def combine(review: Review, scanned: list[Finding], texts: dict[str, str]) -> list[Finding]:
    """All findings in one list, the most serious ones first. Every one of them passes the last check here."""
    return merge([finding for finding in [*review.findings, *scanned] if is_real(finding, texts)])


def describe_review(findings: list[Finding], reports: list[ScannerReport], review: Review) -> dict:
    return {
        "findings": [as_dict(number, finding) for number, finding in enumerate(findings, start=1)],
        "scanners": [asdict(report) for report in reports],
        "reviewed": review.reviewed,
        "partly_reviewed": review.partly_reviewed,
        "not_reviewed": review.not_reviewed,
    }
