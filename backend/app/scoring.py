"""Weighted Verification Engine & Scoring Formula."""
from typing import Any, Dict, List, Optional

BASE_WEIGHTS = {
    "O": 0.15,  # OCR Consistency
    "C": 0.20,  # Multi-Document Consistency
    "I": 0.20,  # Trusted Issuer Check
    "Q": 0.15,  # QR Validation
    "B": 0.15,  # Blockchain Integrity
    "A": 0.15,  # AI Fraud Detection / Authenticity
}


def compute_verification_score(
    score_o: float,
    score_c: float,
    score_i: Optional[float],
    score_q: float,
    score_b: Optional[float],
    score_a: float,
    issuer_unavailable: bool = False,
    blockchain_optional: bool = False,
) -> Dict[str, Any]:
    weights = dict(BASE_WEIGHTS)
    scores = {
        "O": score_o,
        "C": score_c,
        "I": score_i,
        "Q": score_q,
        "B": score_b,
        "A": score_a,
    }

    audit_notes = []
    if issuer_unavailable or score_i is None:
        audit_notes.append("Issuer_Record_Unavailable")
        weights["I"] = 0.0
    if blockchain_optional or score_b is None:
        audit_notes.append("Blockchain_Optional_Not_Registered")
        weights["B"] = 0.0

    audit_status = ", ".join(audit_notes) if audit_notes else "OK"

    # Redistribute any zeroed weights proportionally across active modules
    remaining_total = sum(v for v in weights.values() if v > 0)
    if 0 < remaining_total < 1.0:
        scale = 1.0 / remaining_total
        for k in list(weights.keys()):
            if weights[k] > 0:
                weights[k] = round(weights[k] * scale, 6)

    vs = sum(weights[k] * float(scores[k]) for k in weights if weights[k] > 0 and scores[k] is not None)
    vs = max(0.0, min(1.0, vs))
    ts = round(vs * 100.0, 2)
    rs = round(100.0 - ts, 2)

    active_scores = [float(scores[k]) for k in weights if weights[k] > 0 and scores[k] is not None]
    contradiction = (max(active_scores) - min(active_scores)) >= 0.70 if active_scores else False

    flags: List[str] = []
    if ts >= 80.0:
        if contradiction:
            decision = "MANUAL REVIEW"
            flags.append("STRONG_MODULE_CONTRADICTION: Forced manual review despite high Trust Score.")
        else:
            decision = "VERIFIED"
    elif ts >= 50.0:
        decision = "MANUAL REVIEW"
    else:
        decision = "SUSPICIOUS"

    return {
        "verification_score": round(vs, 4),
        "trust_score": ts,
        "risk_score": rs,
        "decision": decision,
        "weights_used": weights,
        "audit_status": audit_status,
        "contradiction_detected": contradiction,
        "scoring_flags": flags,
    }
