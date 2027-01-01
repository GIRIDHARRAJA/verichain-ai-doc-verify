from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    JSON,
    Text,
    Boolean,
)
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class TrustedIssuerRecord(Base):
    __tablename__ = "trusted_issuer_records"

    id = Column(Integer, primary_key=True, index=True)
    certificate_number = Column(String(120), unique=True, nullable=False, index=True)
    registration_number = Column(String(120), nullable=True, index=True)
    name = Column(String(200), nullable=False, index=True)
    date_of_birth = Column(String(50), nullable=True)
    institution = Column(String(250), nullable=False)
    qualification = Column(String(250), nullable=False)
    document_type = Column(String(80), nullable=False, default="Academic")
    issue_date = Column(String(50), nullable=True)
    expiry_date = Column(String(50), nullable=True)
    status = Column(String(40), nullable=False, default="Valid")  # Valid | Revoked | Expired
    issuer_available = Column(Boolean, nullable=False, default=True)
    qr_payload = Column(Text, nullable=True)
    file_hash = Column(String(128), nullable=True)
    phash = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class VerificationAuditLog(Base):
    __tablename__ = "verification_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    packet_id = Column(String(100), unique=True, nullable=False, index=True)
    packet_label = Column(String(200), nullable=True)
    document_count = Column(Integer, nullable=False, default=0)
    document_names = Column(JSON, nullable=False, default=list)

    # Module scores (0.0 to 1.0)
    score_o = Column(Float, nullable=False, default=0.0)
    score_c = Column(Float, nullable=False, default=0.0)
    score_i = Column(Float, nullable=True)
    score_q = Column(Float, nullable=False, default=0.0)
    score_b = Column(Float, nullable=False, default=0.0)
    score_a = Column(Float, nullable=False, default=0.0)

    verification_score = Column(Float, nullable=False, default=0.0)
    trust_score = Column(Float, nullable=False, default=0.0)
    risk_score = Column(Float, nullable=False, default=100.0)
    decision = Column(String(40), nullable=False)  # VERIFIED | MANUAL REVIEW | SUSPICIOUS

    weights_used = Column(JSON, nullable=False, default=dict)
    audit_status = Column(String(100), nullable=False, default="OK")
    flag_reasons = Column(JSON, nullable=False, default=list)
    blockchain_status = Column(String(120), nullable=False, default="NOT_REGISTERED")
    detailed_report = Column(JSON, nullable=False, default=dict)

    created_at = Column(DateTime(timezone=True), default=utcnow, index=True)
