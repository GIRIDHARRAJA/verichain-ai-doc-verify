"""FastAPI Backend for AI-Based Multi-Document Verification Using Blockchain."""
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.blockchain import ledger
from app.config import CORS_ORIGINS, HEATMAP_DIR, SAMPLE_PACKETS_DIR, UPLOAD_DIR
from app.database import get_db, init_db
from app.models import TrustedIssuerRecord, VerificationAuditLog
from app.pipeline.blockchain_check import (
    check_blockchain_integrity,
    compute_fields_hash,
    compute_phash,
    compute_sha256_file,
)
from app.pipeline.consistency import analyze_consistency
from app.pipeline.fraud_detection import detect_fraud
from app.pipeline.issuer_qr import verify_qr_and_issuer
from app.pipeline.ocr_extraction import extract_ocr_and_fields
from app.pipeline.preprocessing import preprocess_document
from app.scoring import compute_verification_score

app = FastAPI(
    title="AI Multi-Document Verification API",
    version="1.0.0",
    description="6-module verification pipeline with PostgreSQL issuer store and tamper-evident blockchain ledger.",
)

from io import BytesIO
from fastapi.responses import StreamingResponse
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve generated ELA heatmaps and uploaded previews
app.mount("/files/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
app.mount("/files/heatmaps", StaticFiles(directory=str(HEATMAP_DIR)), name="heatmaps")


@app.on_event("startup")
def on_startup():
    try:
        init_db()
    except Exception as exc:
        print(f"[WARN] Database initialization deferred: {exc}")


class IssuerCreatePayload(BaseModel):
    certificate_number: str
    registration_number: Optional[str] = ""
    name: str
    date_of_birth: Optional[str] = ""
    institution: str
    qualification: str
    document_type: str = "Academic"
    issue_date: Optional[str] = ""
    expiry_date: Optional[str] = ""
    status: str = "Valid"
    issuer_available: bool = True


@app.get("/api/health")
def health_check():
    chain_status = ledger.verify_chain_integrity()
    return {
        "status": "ok",
        "blockchain": chain_status,
    }


@app.get("/api/blockchain")
def get_blockchain_ledger():
    return {
        "integrity": ledger.verify_chain_integrity(),
        "chain": ledger.get_chain(),
    }


@app.get("/api/issuers")
def list_issuers(db: Session = Depends(get_db)):
    rows = db.query(TrustedIssuerRecord).order_by(TrustedIssuerRecord.id.desc()).all()
    return [
        {
            "id": r.id,
            "certificate_number": r.certificate_number,
            "registration_number": r.registration_number,
            "name": r.name,
            "date_of_birth": r.date_of_birth,
            "institution": r.institution,
            "qualification": r.qualification,
            "document_type": r.document_type,
            "issue_date": r.issue_date,
            "expiry_date": r.expiry_date,
            "status": r.status,
            "issuer_available": r.issuer_available,
            "file_hash": r.file_hash,
            "phash": r.phash,
        }
        for r in rows
    ]


@app.post("/api/register-document")
async def register_genuine_document(
    certificate_number: str = Form(...),
    name: str = Form(...),
    institution: str = Form(...),
    qualification: str = Form(...),
    registration_number: str = Form(""),
    date_of_birth: str = Form(""),
    document_type: str = Form("Academic"),
    issue_date: str = Form(""),
    expiry_date: str = Form(""),
    status: str = Form("Valid"),
    issuer_available: bool = Form(True),
    file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
):
    fields = {
        "name": name,
        "date_of_birth": date_of_birth,
        "certificate_number": certificate_number,
        "registration_number": registration_number,
        "institution": institution,
        "qualification": qualification,
        "issue_date": issue_date,
        "expiry_date": expiry_date,
    }
    sha256_hash = ""
    phash = ""

    if file and file.filename:
        save_path = UPLOAD_DIR / f"reg_{uuid.uuid4().hex[:8]}_{file.filename}"
        with open(save_path, "wb") as f:
            shutil.copyfileobj(file.file, f)
        sha256_hash = compute_sha256_file(save_path)
        try:
            if save_path.suffix.lower() != ".pdf":
                phash = compute_phash(Image.open(save_path).convert("RGB"))
        except Exception:
            phash = ""
    else:
        sha256_hash = compute_fields_hash(fields)

    fields_hash = compute_fields_hash(fields)
    qr_payload = f"{certificate_number}|{name}|{registration_number}"

    existing = (
        db.query(TrustedIssuerRecord)
        .filter_by(certificate_number=certificate_number)
        .first()
    )
    if existing:
        existing.name = name
        existing.registration_number = registration_number
        existing.date_of_birth = date_of_birth
        existing.institution = institution
        existing.qualification = qualification
        existing.document_type = document_type
        existing.issue_date = issue_date
        existing.expiry_date = expiry_date or None
        existing.status = status
        existing.issuer_available = issuer_available
        existing.qr_payload = qr_payload
        existing.file_hash = sha256_hash
        existing.phash = phash or existing.phash
    else:
        db.add(
            TrustedIssuerRecord(
                certificate_number=certificate_number,
                registration_number=registration_number,
                name=name,
                date_of_birth=date_of_birth,
                institution=institution,
                qualification=qualification,
                document_type=document_type,
                issue_date=issue_date,
                expiry_date=expiry_date or None,
                status=status,
                issuer_available=issuer_available,
                qr_payload=qr_payload,
                file_hash=sha256_hash,
                phash=phash or None,
            )
        )
    db.commit()

    block = ledger.add_document_block(
        certificate_number=certificate_number,
        name=name,
        document_type=document_type,
        sha256_hash=sha256_hash,
        fields_hash=fields_hash,
        phash=phash or None,
        metadata={"institution": institution, "qualification": qualification},
    )

    return {
        "message": "Document registered in PostgreSQL trusted issuer store and blockchain ledger.",
        "certificate_number": certificate_number,
        "sha256_hash": sha256_hash,
        "fields_hash": fields_hash,
        "phash": phash,
        "block": block,
    }


@app.post("/api/verify-packet")
async def verify_packet(
    files: List[UploadFile] = File(...),
    packet_label: str = Form("Uploaded Packet"),
    db: Session = Depends(get_db),
):
    if not files:
        raise HTTPException(status_code=400, detail="Please upload at least one document.")

    packet_id = f"PKT-{uuid.uuid4().hex[:8].upper()}"
    packet_dir = UPLOAD_DIR / packet_id
    packet_dir.mkdir(parents=True, exist_ok=True)

    doc_results: List[Dict[str, Any]] = []
    all_flags: List[str] = []

    for upload in files:
        safe_name = Path(upload.filename or f"doc_{uuid.uuid4().hex[:6]}.png").name
        file_path = packet_dir / safe_name
        with open(file_path, "wb") as f:
            shutil.copyfileobj(upload.file, f)

        # 1. Preprocessing
        prep = preprocess_document(file_path, packet_dir / "clean")
        primary_rgb: Image.Image = prep["primary_image_rgb"]
        primary_np_rgb = np.array(primary_rgb)

        # 2. OCR & Field Extraction
        ocr = extract_ocr_and_fields(
            prep["primary_thresh"],
            prep["primary_gray"],
            fallback_filename=safe_name,
            file_path=file_path,
        )

        # 4. QR & Trusted Issuer Verification
        issuer_qr = verify_qr_and_issuer(
            db,
            primary_np_rgb,
            ocr["fields"],
            file_hash=compute_sha256_file(file_path),
        )
        all_flags.extend(issuer_qr["flags"])

        # 5. AI Fraud Detection (ELA + Geometry + ResNet-50 wrapper)
        heatmap_name = f"{packet_id}_{file_path.stem}_ela.png"
        fraud = detect_fraud(
            primary_rgb,
            ocr["bboxes"],
            HEATMAP_DIR / heatmap_name,
        )
        all_flags.extend(fraud["flags"])

        # 6. Blockchain Integrity Check
        bchain = check_blockchain_integrity(
            file_path=file_path,
            clean_img_pil=primary_rgb,
            fields=ocr["fields"],
            is_digital_pdf=prep["is_pdf"],
        )
        all_flags.extend(bchain["flags"])

        doc_results.append(
            {
                "filename": safe_name,
                "original_url": f"/files/uploads/{packet_id}/{safe_name}",
                "heatmap_url": f"/files/heatmaps/{heatmap_name}",
                "is_pdf": prep["is_pdf"],
                "page_count": prep["page_count"],
                "skew_angles": prep["skew_angles"],
                "ocr_engine": ocr["ocr_engine"],
                "fields": ocr["fields"],
                "ocr_score": ocr["score"],
                "avg_confidence": ocr["avg_confidence"],
                "completeness": ocr["completeness"],
                "signature": ocr["signature"],
                "qr": {
                    "payload": issuer_qr["qr_payload"],
                    "status": issuer_qr["qr_status"],
                    "score": issuer_qr["qr_score"],
                },
                "issuer": {
                    "status": issuer_qr["issuer_status"],
                    "score": issuer_qr["issuer_score"],
                    "unavailable": issuer_qr["issuer_unavailable"],
                    "record": issuer_qr["issuer_record"],
                },
                "fraud": {
                    "score": fraud["score"],
                    "ela": fraud["ela"],
                    "geometry_score": fraud["geometry_score"],
                    "model_info": fraud["model_info"],
                },
                "blockchain": bchain,
            }
        )

    # 3. Multi-Document Consistency Analysis
    consistency = analyze_consistency(doc_results)
    all_flags.extend(consistency["flags"])

    # Aggregate packet-level scores
    score_o = sum(d["ocr_score"] for d in doc_results) / len(doc_results)
    score_c = consistency["score"]
    score_q = sum(d["qr"]["score"] for d in doc_results) / len(doc_results)
    score_b = sum(d["blockchain"]["score"] for d in doc_results) / len(doc_results)
    score_a = sum(d["fraud"]["score"] for d in doc_results) / len(doc_results)

    any_issuer_unavailable = any(d["issuer"]["unavailable"] for d in doc_results)
    available_issuer_scores = [
        d["issuer"]["score"] for d in doc_results if d["issuer"]["score"] is not None
    ]
    if available_issuer_scores and not any_issuer_unavailable:
        score_i = sum(available_issuer_scores) / len(available_issuer_scores)
    elif available_issuer_scores:
        score_i = sum(available_issuer_scores) / len(available_issuer_scores)
    else:
        score_i = None

    all_blockchain_not_registered = all(
        d["blockchain"]["match"]["match_type"] == "NOT_FOUND_ON_CHAIN"
        for d in doc_results
    )

    scoring = compute_verification_score(
        score_o=score_o,
        score_c=score_c,
        score_i=score_i,
        score_q=score_q,
        score_b=None if all_blockchain_not_registered else score_b,
        score_a=score_a,
        issuer_unavailable=(score_i is None),
        blockchain_optional=all_blockchain_not_registered,
    )
    all_flags.extend(scoring["scoring_flags"])

    # Deduplicate flags preserving order
    unique_flags = list(dict.fromkeys(all_flags))

    blockchain_summary = (
        "EXACT_MATCH"
        if all(d["blockchain"]["match"]["matched"] for d in doc_results)
        else "PARTIAL_OR_UNREGISTERED"
    )

    response_payload = {
        "packet_id": packet_id,
        "packet_label": packet_label,
        "document_count": len(doc_results),
        "module_scores": {
            "O": round(score_o, 4),
            "C": round(score_c, 4),
            "I": round(score_i, 4) if score_i is not None else None,
            "Q": round(score_q, 4),
            "B": round(score_b, 4),
            "A": round(score_a, 4),
        },
        "scoring": scoring,
        "blockchain_status": blockchain_summary,
        "flag_reasons": unique_flags,
        "consistency": consistency,
        "documents": doc_results,
    }

    # Persist to PostgreSQL audit log
    try:
        log = VerificationAuditLog(
            packet_id=packet_id,
            packet_label=packet_label,
            document_count=len(doc_results),
            document_names=[d["filename"] for d in doc_results],
            score_o=round(score_o, 4),
            score_c=round(score_c, 4),
            score_i=round(score_i, 4) if score_i is not None else None,
            score_q=round(score_q, 4),
            score_b=round(score_b, 4),
            score_a=round(score_a, 4),
            verification_score=scoring["verification_score"],
            trust_score=scoring["trust_score"],
            risk_score=scoring["risk_score"],
            decision=scoring["decision"],
            weights_used=scoring["weights_used"],
            audit_status=scoring["audit_status"],
            flag_reasons=unique_flags,
            blockchain_status=blockchain_summary,
            detailed_report=response_payload,
        )
        db.add(log)
        db.commit()
    except Exception as exc:
        db.rollback()
        response_payload["audit_db_warning"] = f"Audit log not persisted: {exc}"

    return response_payload


@app.get("/api/audit-logs")
def get_audit_logs(limit: int = 50, db: Session = Depends(get_db)):
    logs = (
        db.query(VerificationAuditLog)
        .order_by(VerificationAuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": l.id,
            "packet_id": l.packet_id,
            "packet_label": l.packet_label,
            "document_count": l.document_count,
            "document_names": l.document_names,
            "scores": {
                "O": l.score_o,
                "C": l.score_c,
                "I": l.score_i,
                "Q": l.score_q,
                "B": l.score_b,
                "A": l.score_a,
            },
            "trust_score": l.trust_score,
            "risk_score": l.risk_score,
            "decision": l.decision,
            "audit_status": l.audit_status,
            "blockchain_status": l.blockchain_status,
            "flag_reasons": l.flag_reasons,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]


@app.get("/api/sample-packets")
def list_sample_packets():
    packets = []
    if SAMPLE_PACKETS_DIR.exists():
        for folder in sorted(SAMPLE_PACKETS_DIR.iterdir()):
            if folder.is_dir():
                packets.append(
                    {
                        "name": folder.name,
                        "files": [f.name for f in sorted(folder.iterdir()) if f.is_file()],
                    }
                )
    return packets


class IssuerUpdatePayload(BaseModel):
    status: Optional[str] = None
    issuer_available: Optional[bool] = None


@app.patch("/api/issuers/{issuer_id}")
def update_issuer(
    issuer_id: int,
    payload: IssuerUpdatePayload,
    db: Session = Depends(get_db),
):
    record = db.query(TrustedIssuerRecord).filter_by(id=issuer_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="Issuer record not found.")
    if payload.status is not None:
        if payload.status not in ("Valid", "Expired", "Revoked"):
            raise HTTPException(status_code=400, detail="Invalid status value.")
        record.status = payload.status
    if payload.issuer_available is not None:
        record.issuer_available = payload.issuer_available
    db.commit()
    db.refresh(record)
    return {
        "id": record.id,
        "certificate_number": record.certificate_number,
        "status": record.status,
        "issuer_available": record.issuer_available,
    }


@app.get("/api/audit-logs/{packet_id}")
def get_audit_log_detail(packet_id: str, db: Session = Depends(get_db)):
    log = db.query(VerificationAuditLog).filter_by(packet_id=packet_id).first()
    if not log:
        raise HTTPException(status_code=404, detail="Audit log not found.")
    return log.detailed_report


@app.get("/api/audit-logs/{packet_id}/pdf")
def export_audit_log_pdf(packet_id: str, db: Session = Depends(get_db)):
    from datetime import datetime, timezone
    from reportlab.lib import colors

    log = db.query(VerificationAuditLog).filter_by(packet_id=packet_id).first()
    if not log:
        raise HTTPException(status_code=404, detail="Audit log not found.")

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    w, h = letter
    margin = 45

    def draw_header():
        c.setFillColor(colors.HexColor("#0f172a"))
        c.rect(0, h - 82, w, 82, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 18)
        c.drawString(margin, h - 38, "VeriChain AI")
        c.setFont("Helvetica", 10)
        c.setFillColor(colors.HexColor("#cbd5e1"))
        c.drawString(margin, h - 56, "Multi-Document AI & Blockchain Verification Report")
        c.setFont("Helvetica", 9)
        c.drawRightString(w - margin, h - 38, f"Packet ID: {log.packet_id}")
        gen_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        c.drawRightString(w - margin, h - 54, f"Generated: {gen_time}")

    def draw_footer():
        c.setStrokeColor(colors.HexColor("#e2e8f0"))
        c.line(margin, 42, w - margin, 42)
        c.setFillColor(colors.HexColor("#64748b"))
        c.setFont("Helvetica", 8)
        c.drawString(margin, 28, "Confidential — Generated by VeriChain AI Verification Framework")
        c.drawRightString(w - margin, 28, "Page 1")

    draw_header()
    y = h - 108

    # Decision Color Palette
    if log.decision == "VERIFIED":
        badge_bg, badge_fg = colors.HexColor("#dcfce7"), colors.HexColor("#166534")
    elif log.decision == "MANUAL REVIEW":
        badge_bg, badge_fg = colors.HexColor("#fef3c7"), colors.HexColor("#92400e")
    else:
        badge_bg, badge_fg = colors.HexColor("#ffe4e6"), colors.HexColor("#9f1239")

    # 3 KPI Cards Row
    card_w = (w - 2 * margin - 20) / 3
    card_h = 68

    # Card 1: Decision
    c.setFillColor(colors.HexColor("#f8fafc"))
    c.setStrokeColor(colors.HexColor("#e2e8f0"))
    c.roundRect(margin, y - card_h, card_w, card_h, 6, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#64748b"))
    c.setFont("Helvetica-Bold", 8)
    c.drawString(margin + 12, y - 18, "OVERALL DECISION")
    c.setFillColor(badge_bg)
    c.roundRect(margin + 12, y - 50, card_w - 24, 24, 4, fill=1, stroke=0)
    c.setFillColor(badge_fg)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(margin + card_w / 2, y - 42, log.decision)

    # Card 2: Trust Score
    x2 = margin + card_w + 10
    c.setFillColor(colors.HexColor("#f8fafc"))
    c.setStrokeColor(colors.HexColor("#e2e8f0"))
    c.roundRect(x2, y - card_h, card_w, card_h, 6, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#64748b"))
    c.setFont("Helvetica-Bold", 8)
    c.drawString(x2 + 12, y - 18, "TRUST SCORE (TS)")
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 20)
    c.drawString(x2 + 12, y - 46, f"{log.trust_score:.2f}")
    c.setFont("Helvetica", 10)
    c.setFillColor(colors.HexColor("#64748b"))
    c.drawString(x2 + 78, y - 44, "/ 100")

    # Card 3: Risk Score
    x3 = margin + 2 * (card_w + 10)
    c.setFillColor(colors.HexColor("#f8fafc"))
    c.setStrokeColor(colors.HexColor("#e2e8f0"))
    c.roundRect(x3, y - card_h, card_w, card_h, 6, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#64748b"))
    c.setFont("Helvetica-Bold", 8)
    c.drawString(x3 + 12, y - 18, "RISK SCORE (RS)")
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 20)
    c.drawString(x3 + 12, y - 46, f"{log.risk_score:.2f}")
    c.setFont("Helvetica", 10)
    c.setFillColor(colors.HexColor("#64748b"))
    c.drawString(x3 + 78, y - 44, "/ 100")

    y -= card_h + 20

    # Metadata bar
    c.setFillColor(colors.HexColor("#334155"))
    c.setFont("Helvetica", 9)
    c.drawString(margin, y, f"Packet Label: {log.packet_label or '-'}    |    Documents: {log.document_count}    |    Audit Status: {log.audit_status}    |    Blockchain: {log.blockchain_status}")
    y -= 24

    # 6-Module Breakdown Table
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(margin, y, "6-Module Verification Breakdown")
    y -= 10

    table_w = w - 2 * margin
    c.setFillColor(colors.HexColor("#e2e8f0"))
    c.rect(margin, y - 20, table_w, 20, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#1e293b"))
    c.setFont("Helvetica-Bold", 8)
    c.drawString(margin + 10, y - 13, "MODULE")
    c.drawString(margin + 215, y - 13, "WEIGHT")
    c.drawString(margin + 285, y - 13, "SCORE")
    c.drawString(margin + 355, y - 13, "VISUAL")
    y -= 20

    weights = log.weights_used or {}
    rows = [
        ("O — OCR Consistency", weights.get("O", 0), log.score_o),
        ("C — Multi-Document Consistency", weights.get("C", 0), log.score_c),
        ("I — Trusted Issuer Verification", weights.get("I", 0), log.score_i),
        ("Q — QR Code Validation", weights.get("Q", 0), log.score_q),
        ("B — Blockchain Integrity", weights.get("B", 0), log.score_b),
        ("A — AI Fraud / ELA Authenticity", weights.get("A", 0), log.score_a),
    ]
    for idx, (label, wt, val) in enumerate(rows):
        row_h = 24
        if idx % 2 == 1:
            c.setFillColor(colors.HexColor("#f8fafc"))
            c.rect(margin, y - row_h, table_w, row_h, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#1e293b"))
        c.setFont("Helvetica", 9)
        c.drawString(margin + 10, y - 15, label)
        c.drawString(margin + 215, y - 15, f"{wt * 100:.1f}%")
        if val is None:
            c.setFillColor(colors.HexColor("#64748b"))
            c.drawString(margin + 285, y - 15, "N/A")
        else:
            c.setFillColor(colors.HexColor("#0f172a"))
            c.drawString(margin + 285, y - 15, f"{val:.2f}")
            bar_x = margin + 355
            bar_w = 140
            c.setFillColor(colors.HexColor("#e2e8f0"))
            c.roundRect(bar_x, y - 16, bar_w, 8, 3, fill=1, stroke=0)
            bar_color = "#16a34a" if val >= 0.8 else ("#d97706" if val >= 0.5 else "#e11d48")
            c.setFillColor(colors.HexColor(bar_color))
            c.roundRect(bar_x, y - 16, max(4, bar_w * min(1.0, val)), 8, 3, fill=1, stroke=0)
        y -= row_h

    y -= 20

    # Document Summary Section
    docs = (log.detailed_report or {}).get("documents", [])
    if docs:
        c.setFillColor(colors.HexColor("#0f172a"))
        c.setFont("Helvetica-Bold", 11)
        c.drawString(margin, y, "Uploaded Documents Summary")
        y -= 14
        c.setFont("Helvetica", 8.5)
        for d in docs[:6]:
            if y < 120:
                break
            c.setFillColor(colors.HexColor("#f8fafc"))
            c.setStrokeColor(colors.HexColor("#e2e8f0"))
            c.roundRect(margin, y - 34, table_w, 34, 4, fill=1, stroke=1)
            c.setFillColor(colors.HexColor("#0f172a"))
            c.setFont("Helvetica-Bold", 9)
            c.drawString(margin + 10, y - 13, str(d.get("filename", ""))[:60])
            c.setFillColor(colors.HexColor("#475569"))
            c.setFont("Helvetica", 8)
            sha = (d.get("blockchain", {}) or {}).get("sha256_hash", "")[:24]
            qr_st = (d.get("qr", {}) or {}).get("status", "-")
            iss_st = (d.get("issuer", {}) or {}).get("status", "-")
            c.drawString(margin + 10, y - 26, f"QR: {qr_st}   |   Issuer: {iss_st}   |   SHA-256: {sha}...")
            y -= 42

    y -= 8

    # Flag Reasons Box
    flags = log.flag_reasons or []
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(margin, y, "Audit Flags & Notes")
    y -= 12
    box_h = max(36, min(140, 18 + len(flags[:8]) * 14))
    bg = "#f0fdf4" if not flags else "#fffbeb"
    bd = "#bbf7d0" if not flags else "#fde68a"
    fg = "#166534" if not flags else "#92400e"
    c.setFillColor(colors.HexColor(bg))
    c.setStrokeColor(colors.HexColor(bd))
    c.roundRect(margin, y - box_h, table_w, box_h, 5, fill=1, stroke=1)
    c.setFillColor(colors.HexColor(fg))
    c.setFont("Helvetica", 9)
    if not flags:
        c.drawString(margin + 12, y - 22, "No anomalies or warning flags detected. Document packet passed all active verification layers.")
    else:
        fy = y - 16
        for f in flags[:8]:
            c.drawString(margin + 12, fy, f"• {str(f)[:95]}")
            fy -= 14

    draw_footer()
    c.save()
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{packet_id}_report.pdf"'},
    )


@app.post("/api/verify-sample/{packet_name}")
async def verify_sample_packet(packet_name: str, db: Session = Depends(get_db)):
    folder = SAMPLE_PACKETS_DIR / packet_name
    if not folder.exists() or not folder.is_dir():
        raise HTTPException(status_code=404, detail=f"Sample packet '{packet_name}' not found.")
    sample_files = [f for f in sorted(folder.iterdir()) if f.is_file()]
    if not sample_files:
        raise HTTPException(status_code=400, detail="Sample packet folder is empty.")

    uploads = []
    handles = []
    try:
        for fp in sample_files:
            fh = open(fp, "rb")
            handles.append(fh)
            uploads.append(UploadFile(filename=fp.name, file=fh))
        return await verify_packet(
            files=uploads,
            packet_label=f"Sample: {packet_name}",
            db=db,
        )
    finally:
        for fh in handles:
            fh.close()
