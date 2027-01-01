"""Module 3: Multi-Document Consistency Analysis."""
from typing import Any, Dict, List
from difflib import SequenceMatcher

try:
    from rapidfuzz import fuzz
    HAS_RAPIDFUZZ = True
except ImportError:
    HAS_RAPIDFUZZ = False


COMPARE_FIELDS = [
    "name",
    "date_of_birth",
    "registration_number",
    "institution",
    "qualification",
]


def _similarity(a: str, b: str) -> float:
    a_norm = (a or "").strip().lower()
    b_norm = (b or "").strip().lower()
    if not a_norm or not b_norm:
        return -1.0  # Missing on one side
    if HAS_RAPIDFUZZ:
        return fuzz.token_sort_ratio(a_norm, b_norm) / 100.0
    return SequenceMatcher(None, a_norm, b_norm).ratio()


def analyze_consistency(documents: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Compare extracted fields across all uploaded documents in a packet.
    Returns explicit flag reasons, field comparison table, and score C (0.0 to 1.0).
    """
    if len(documents) < 2:
        return {
            "score": 0.90,
            "comparisons": [],
            "flags": [],
            "note": "Single-document packet; cross-document comparison skipped.",
        }

    comparisons: List[Dict[str, Any]] = []
    flags: List[str] = []
    field_scores: List[float] = []

    for field in COMPARE_FIELDS:
        values = [
            {
                "document": d["filename"],
                "value": (d.get("fields", {}).get(field) or "").strip(),
            }
            for d in documents
        ]
        non_empty = [v for v in values if v["value"]]
        mismatch = False
        min_sim = 1.0

        if len(non_empty) >= 2:
            for i in range(len(non_empty)):
                for j in range(i + 1, len(non_empty)):
                    sim = _similarity(non_empty[i]["value"], non_empty[j]["value"])
                    if sim >= 0:
                        min_sim = min(min_sim, sim)
            # Institution & qualification naturally differ between Degree and ID Proof
            threshold = 0.85 if field in ("name", "date_of_birth", "registration_number") else 0.50
            if min_sim < threshold:
                mismatch = True
                if field in ("name", "date_of_birth", "registration_number"):
                    flags.append(
                        f"CROSS_DOC_MISMATCH_{field.upper()}: "
                        + " vs ".join(f"{v['document']}='{v['value']}'" for v in non_empty)
                    )
            field_scores.append(min_sim if field in ("name", "date_of_birth", "registration_number") else max(min_sim, 0.7))

        comparisons.append(
            {
                "field": field,
                "values": values,
                "min_similarity": round(min_sim, 3) if len(non_empty) >= 2 else None,
                "mismatch": mismatch,
            }
        )

    score = sum(field_scores) / len(field_scores) if field_scores else 0.75
    return {
        "score": round(max(0.0, min(1.0, score)), 4),
        "comparisons": comparisons,
        "flags": flags,
        "note": "Compared across uploaded documents using fuzzy matching.",
    }
