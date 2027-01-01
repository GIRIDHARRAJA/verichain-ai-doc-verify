"""Module 4: Trusted Source (Issuer) & QR Verification."""
import json
import re
from typing import Any, Dict, List
import numpy as np
from sqlalchemy.orm import Session
from app.models import TrustedIssuerRecord

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

try:
    from pyzbar.pyzbar import decode as pyzbar_decode
    HAS_PYZBAR = True
except ImportError:
    HAS_PYZBAR = False


def decode_qr_from_image(img_rgb_or_gray: np.ndarray) -> str:
    if HAS_PYZBAR:
        try:
            decoded = pyzbar_decode(img_rgb_or_gray)
            if decoded:
                return decoded[0].data.decode("utf-8", errors="ignore").strip()
        except Exception:
            pass
    if HAS_CV2:
        try:
            detector = cv2.QRCodeDetector()
            data, _, _ = detector.detectAndDecode(img_rgb_or_gray)
            if data:
                return data.strip()
        except Exception:
            pass
    return ""


def verify_qr_and_issuer(
    db: Session,
    image_np: np.ndarray,
    fields: Dict[str, str],
    file_hash: str = "",
) -> Dict[str, Any]:
    """
    Scan QR code and compare with extracted fields -> Q score.
    Query PostgreSQL trusted_issuer_records -> I score.
    If issuer_available is False -> set Issuer_Record_Unavailable flag
    and return issuer_score=None so scoring engine redistributes weight.
    """
    flags: List[str] = []
    qr_data = decode_qr_from_image(image_np)
    cert_no = (fields.get("certificate_number") or "").strip()
    name = (fields.get("name") or "").strip()

    # QR validation score Q
    if not qr_data:
        qr_score = 0.80
        qr_status = "QR_NOT_PRESENT_NEUTRAL"
    elif qr_data.lstrip().startswith("{"):
        # Handle W3C Verifiable Credential JSON QR codes (e.g., Infosys Springboard / SunbirdRC)
        try:
            vc = json.loads(qr_data)
            subj = vc.get("credentialSubject") or {}
            proof = vc.get("proof") or {}
            if "VerifiableCredential" in (vc.get("type") or []) and subj.get("issuedTo") and proof.get("jws"):
                qr_score = 1.0
                qr_status = "QR_VERIFIED_VC_JSON"
                if not name:
                    name = str(subj.get("issuedTo", "")).strip()
            else:
                qr_score = 0.65
                qr_status = "QR_JSON_PARTIAL"
        except json.JSONDecodeError:
            qr_score = 0.40
            qr_status = "QR_JSON_INVALID"
    elif "APPLICATION NO" in qr_data.upper() or "APPLICANT NAME" in qr_data.upper():
        # Handle government e-Sevai / key-value text QR payloads (e.g., TN Nativity/Community/Income certs)
        qr_score = 0.95
        qr_status = "QR_VERIFIED_GOV_KV"
        if not name:
            m = re.search(r"Applicant Name\s*:\s*([A-Za-z .]+?)(?:\s+Service|\s+Address|$)", qr_data, re.IGNORECASE)
            if m:
                name = m.group(1).strip()
        if not cert_no:
            m = re.search(r"Application No\.?\s*:\s*([A-Za-z0-9\-/]+)", qr_data, re.IGNORECASE)
            if m:
                cert_no = m.group(1).strip()
    else:
        qr_upper = qr_data.upper()
        cert_match = bool(cert_no and cert_no.upper() in qr_upper)
        name_match = bool(name and name.upper() in qr_upper)
        if cert_match and name_match:
            qr_score = 1.0
            qr_status = "QR_VERIFIED_EXACT"
        elif cert_match or name_match:
            qr_score = 0.65
            qr_status = "QR_PARTIAL_MATCH"
            flags.append(f"QR_PARTIAL_MISMATCH: QR payload '{qr_data}' does not fully match extracted fields.")
        else:
            qr_score = 0.15
            qr_status = "QR_MISMATCH"
            flags.append(f"QR_FIELD_MISMATCH: QR payload '{qr_data}' conflicts with extracted fields.")

    # Lookup certificate number from OCR or QR payload
    lookup_cert = cert_no
    if not lookup_cert and qr_data and "|" in qr_data:
        lookup_cert = qr_data.split("|")[0].strip()

    record = None
    if file_hash:
        record = (
            db.query(TrustedIssuerRecord)
            .filter(TrustedIssuerRecord.file_hash == file_hash)
            .first()
        )
    if not record and lookup_cert:
        record = (
            db.query(TrustedIssuerRecord)
            .filter(TrustedIssuerRecord.certificate_number.ilike(lookup_cert))
            .first()
        )
    if not record and name:
        record = (
            db.query(TrustedIssuerRecord)
            .filter(TrustedIssuerRecord.name.ilike(name))
            .first()
        )

    issuer_unavailable = False
    ai_institution = (fields.get("institution") or "").strip()
    if not record:
        if qr_status in ("QR_VERIFIED_VC_JSON", "QR_VERIFIED_GOV_KV"):
            issuer_status = "Verified via QR / AI Issuer"
            issuer_score = 0.85
            label = ai_institution or qr_status
            flags.append(f"ISSUER_IDENTIFIED_BY_QR_AI: Recognized '{label}' (not yet registered locally).")
        elif ai_institution:
            issuer_status = f"AI Identified ({ai_institution})"
            issuer_score = 0.70
            flags.append(f"ISSUER_IDENTIFIED_BY_AI: '{ai_institution}' detected (not yet in local DB).")
        else:
            issuer_status = "Unregistered (Weight Redistributed)"
            issuer_score = None
            issuer_unavailable = True
    elif not record.issuer_available:
        issuer_status = "Unavailable"
        issuer_score = None  # Trigger weight redistribution
        issuer_unavailable = True
        flags.append("Issuer_Record_Unavailable: Trusted issuer endpoint offline; weight redistributed.")
    elif record.status == "Valid":
        if name and record.name.strip().lower() != name.strip().lower():
            issuer_status = "Name Mismatch"
            issuer_score = 0.25
            flags.append(
                f"ISSUER_NAME_MISMATCH: Document '{name}' != Issuer '{record.name}'."
            )
        else:
            issuer_status = "Valid"
            issuer_score = 1.0
    elif record.status == "Expired":
        issuer_status = "Expired"
        issuer_score = 0.50
        flags.append(f"ISSUER_RECORD_EXPIRED: Certificate {record.certificate_number} has expired.")
    elif record.status == "Revoked":
        issuer_status = "Revoked"
        issuer_score = 0.0
        flags.append(f"ISSUER_RECORD_REVOKED: Certificate {record.certificate_number} was revoked.")
    else:
        issuer_status = record.status
        issuer_score = 0.5

    return {
        "qr_payload": qr_data,
        "qr_status": qr_status,
        "qr_score": round(qr_score, 4),
        "issuer_status": issuer_status,
        "issuer_score": issuer_score,
        "issuer_unavailable": issuer_unavailable,
        "issuer_record": {
            "certificate_number": record.certificate_number,
            "name": record.name,
            "institution": record.institution,
            "qualification": record.qualification,
            "status": record.status,
            "issuer_available": record.issuer_available,
        }
        if record
        else None,
        "flags": flags,
    }
