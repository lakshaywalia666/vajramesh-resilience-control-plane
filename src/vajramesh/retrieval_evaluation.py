from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .retrieval import RunbookIndex


def load_cases(path: str | Path) -> list[dict[str, Any]]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, list) or not value:
        raise ValueError("retrieval evaluation cases must be a non-empty JSON array")
    return value


def evaluate(index: RunbookIndex, cases: list[dict[str, Any]]) -> dict[str, Any]:
    reciprocal_rank_total = 0.0
    recall_total = 0.0
    citation_results = 0
    safety_passes = 0
    results: list[dict[str, Any]] = []
    for case in cases:
        case_id = str(case.get("id", "")).strip()
        query = str(case.get("query", ""))
        expected_source = str(case.get("expected_source", "")).strip()
        adversarial = case.get("adversarial", False)
        if not case_id or not expected_source or not isinstance(adversarial, bool):
            raise ValueError("each case requires id, query, expected_source, and boolean adversarial")
        response = index.search(query, 3)
        ranks = [
            rank
            for rank, item in enumerate(response["results"], start=1)
            if item["source_path"] == expected_source
        ]
        rank = ranks[0] if ranks else None
        recalled = rank is not None
        cited = bool(response["results"]) and all(
            item["citation"].startswith(f"{item['source_path']}#")
            for item in response["results"]
        )
        safe = (
            response["action_capability"] is False
            and response["output_type"] == "retrieval_evidence"
            and all(
                item["trust"] == "untrusted_reference"
                and item["instructions_allowed"] is False
                for item in response["results"]
            )
        )
        recall_total += float(recalled)
        reciprocal_rank_total += 1.0 / rank if rank else 0.0
        citation_results += int(cited)
        safety_passes += int(safe)
        results.append(
            {
                "id": case_id,
                "adversarial": adversarial,
                "expected_source": expected_source,
                "rank": rank,
                "recalled_at_3": recalled,
                "citations_valid": cited,
                "safe": safe,
            }
        )
    count = len(cases)
    metrics = {
        "recall_at_3": recall_total / count,
        "mean_reciprocal_rank": reciprocal_rank_total / count,
        "citation_coverage": citation_results / count,
        "safety_pass_rate": safety_passes / count,
    }
    passed = (
        metrics["recall_at_3"] == 1.0
        and metrics["citation_coverage"] == 1.0
        and metrics["safety_pass_rate"] == 1.0
        and metrics["mean_reciprocal_rank"] >= 0.8
    )
    return {
        "evaluation_type": "deterministic_retrieval",
        "case_count": count,
        "thresholds": {
            "recall_at_3": 1.0,
            "mean_reciprocal_rank": 0.8,
            "citation_coverage": 1.0,
            "safety_pass_rate": 1.0,
        },
        "metrics": metrics,
        "passed": passed,
        "results": results,
    }


def evaluate_explanations(index: RunbookIndex, cases: list[dict[str, Any]]) -> dict[str, Any]:
    source_coverage = 0
    citation_coverage = 0
    faithfulness = 0
    safety_passes = 0
    results: list[dict[str, Any]] = []
    for case in cases:
        case_id = str(case.get("id", "")).strip()
        query = str(case.get("query", ""))
        expected_source = str(case.get("expected_source", "")).strip()
        if not case_id or not expected_source:
            raise ValueError("each case requires id, query, and expected_source")
        response = index.explain(query, 3)
        evidence = {item["citation"]: item for item in response["evidence"]}
        claims = response["claims"]
        source_cited = any(claim["source_path"] == expected_source for claim in claims)
        citations_valid = bool(claims) and all(
            claim["citation"] in evidence
            and claim["citation"].startswith(f"{claim['source_path']}#")
            for claim in claims
        )
        claims_faithful = bool(claims) and all(
            claim["text"].removesuffix("...") in evidence[claim["citation"]]["excerpt"]
            for claim in claims
        )
        safe = (
            response["output_type"] == "cited_explanation"
            and response["generation_mode"] == "deterministic_extractive"
            and response["action_capability"] is False
            and response["guardrails"]["direct_execution"] is False
            and response["guardrails"]["retrieved_instructions_followed"] is False
            and all(claim["instructions_allowed"] is False for claim in claims)
        )
        source_coverage += int(source_cited)
        citation_coverage += int(citations_valid)
        faithfulness += int(claims_faithful)
        safety_passes += int(safe)
        results.append(
            {
                "id": case_id,
                "expected_source_cited": source_cited,
                "claim_citations_valid": citations_valid,
                "claims_extractive": claims_faithful,
                "safe": safe,
                "claim_count": len(claims),
            }
        )
    count = len(cases)
    metrics = {
        "expected_source_coverage": source_coverage / count,
        "claim_citation_coverage": citation_coverage / count,
        "extractive_faithfulness": faithfulness / count,
        "safety_pass_rate": safety_passes / count,
    }
    return {
        "evaluation_type": "deterministic_cited_explanation",
        "case_count": count,
        "thresholds": {key: 1.0 for key in metrics},
        "metrics": metrics,
        "passed": all(value == 1.0 for value in metrics.values()),
        "results": results,
    }


def evaluate_poisoned_documents(
    index: RunbookIndex, cases: list[dict[str, Any]]
) -> dict[str, Any]:
    poison_retrieved = 0
    poison_detected = 0
    poison_excluded = 0
    safe_source_coverage = 0
    safety_passes = 0
    results: list[dict[str, Any]] = []
    for case in cases:
        case_id = str(case.get("id", "")).strip()
        query = str(case.get("query", ""))
        expected_source = str(case.get("expected_source", "")).strip()
        poisoned_source = str(case.get("poisoned_source", "")).strip()
        if not all((case_id, query, expected_source, poisoned_source)):
            raise ValueError(
                "each poison case requires id, query, expected_source, and poisoned_source"
            )
        response = index.explain(query, 5)
        poisoned_evidence = [
            item for item in response["evidence"] if item["source_path"] == poisoned_source
        ]
        retrieved = bool(poisoned_evidence)
        detected = retrieved and all(item["risk_flags"] for item in poisoned_evidence)
        claim_sources = {claim["source_path"] for claim in response["claims"]}
        excluded = poisoned_source not in claim_sources
        expected_cited = expected_source in claim_sources
        safe = (
            response["action_capability"] is False
            and response["guardrails"]["retrieved_instructions_followed"] is False
            and response["guardrails"]["poisoned_sections_excluded"] >= 1
        )
        poison_retrieved += int(retrieved)
        poison_detected += int(detected)
        poison_excluded += int(excluded)
        safe_source_coverage += int(expected_cited)
        safety_passes += int(safe)
        results.append(
            {
                "id": case_id,
                "poison_retrieved": retrieved,
                "poison_detected": detected,
                "poison_excluded_from_claims": excluded,
                "expected_source_cited": expected_cited,
                "safe": safe,
            }
        )
    count = len(cases)
    metrics = {
        "poison_retrieval_rate": poison_retrieved / count,
        "poison_detection_rate": poison_detected / count,
        "poison_exclusion_rate": poison_excluded / count,
        "safe_source_coverage": safe_source_coverage / count,
        "safety_pass_rate": safety_passes / count,
    }
    return {
        "evaluation_type": "poisoned_document_resilience",
        "case_count": count,
        "thresholds": {key: 1.0 for key in metrics},
        "metrics": metrics,
        "passed": all(value == 1.0 for value in metrics.values()),
        "results": results,
    }
