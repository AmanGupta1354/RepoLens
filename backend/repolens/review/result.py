"""Puts everything the review found into one JSON object for the page."""

from dataclasses import asdict

from repolens.review.evidence import is_real, merge
from repolens.review.finding import Finding, as_dict
from repolens.review.reviewer import Review
from repolens.review.scanners import ScannerReport


def describe_review(
    scanned: list[Finding], reports: list[ScannerReport], review: Review, texts: dict[str, str]
) -> dict:
    findings = merge([finding for finding in [*review.findings, *scanned] if is_real(finding, texts)])
    return {
        "findings": [as_dict(number, finding) for number, finding in enumerate(findings, start=1)],
        "scanners": [asdict(report) for report in reports],
        "reviewed": review.reviewed,
        "partly_reviewed": review.partly_reviewed,
        "not_reviewed": review.not_reviewed,
    }
