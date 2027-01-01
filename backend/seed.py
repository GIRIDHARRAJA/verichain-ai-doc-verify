"""
Seed script for PostgreSQL trusted issuer store, local blockchain ledger,
and 3 sample test packets (Genuine, Suspicious/Tampered, Manual Review).

Usage:
    python seed.py
"""
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from app.config import SAMPLE_PACKETS_DIR
from app.database import init_db, SessionLocal
from app.models import TrustedIssuerRecord
from app.blockchain import ledger

try:
    import qrcode
    HAS_QRCODE = True
except ImportError:
    HAS_QRCODE = False


def compute_fields_hash(fields: dict) -> str:
    keys = [
        "name",
        "date_of_birth",
        "certificate_number",
        "registration_number",
        "institution",
        "qualification",
        "issue_date",
    ]
    normalized = {k: str(fields.get(k, "") or "").strip().lower() for k in keys}
    return hashlib.sha256(json.dumps(normalized, sort_keys=True).encode("utf-8")).hexdigest()


def compute_phash_safe(img: Image.Image) -> str:
    try:
        import imagehash
        return str(imagehash.phash(img))
    except ImportError:
        small = img.convert("L").resize((8, 8))
        pixels = list(small.getdata())
        avg = sum(pixels) / len(pixels)
        bits = "".join("1" if p > avg else "0" for p in pixels)
        return f"{int(bits, 2):016x}"


def create_certificate_image(
    output_path: Path,
    title: str,
    fields: dict,
    qr_payload: str = "",
    tamper_box: bool = False,
) -> Path:
    img = Image.new("RGB", (1200, 850), color=(252, 251, 248))
    draw = ImageDraw.Draw(img)

    # Border
    draw.rectangle([28, 28, 1172, 822], outline=(30, 58, 95), width=6)
    draw.rectangle([42, 42, 1158, 808], outline=(148, 163, 184), width=2)

    font_lg = ImageFont.load_default()
    draw.text((80, 75), title.upper(), fill=(30, 58, 95), font=font_lg)
    draw.line([(80, 115), (1120, 115)], fill=(30, 58, 95), width=2)

    y = 160
    line_items = [
        ("Name", fields.get("name", "")),
        ("Date of Birth", fields.get("date_of_birth", "")),
        ("Certificate Number", fields.get("certificate_number", "")),
        ("Registration Number", fields.get("registration_number", "")),
        ("Institution", fields.get("institution", "")),
        ("Qualification", fields.get("qualification", "")),
        ("Issue Date", fields.get("issue_date", "")),
        ("Expiry Date", fields.get("expiry_date", "N/A")),
    ]
    for label, val in line_items:
        draw.text((90, y), f"{label}: {val}", fill=(15, 23, 42), font=font_lg)
        y += 56

    # Optional tampered patch for ELA demo
    if tamper_box:
        draw.rectangle([85, 148, 620, 200], fill=(238, 234, 224), outline=(180, 60, 60), width=1)
        draw.text((92, 162), f"Name: {fields.get('name', '')}", fill=(10, 10, 10), font=font_lg)

    # Signature stroke
    draw.text((90, 660), "Authorized Signature:", fill=(71, 85, 105), font=font_lg)
    draw.line([(90, 715), (170, 690), (230, 720), (310, 695), (360, 712)], fill=(15, 23, 42), width=3)

    # QR code
    if qr_payload and HAS_QRCODE:
        qr = qrcode.make(qr_payload)
        qr = qr.resize((180, 180))
        img.paste(qr, (930, 600))
        draw.text((945, 785), "Scan to Verify", fill=(71, 85, 105), font=font_lg)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG")
    return output_path


def seed_database():
    init_db()
    db = SessionLocal()
    try:
        records = [
            {
                "certificate_number": "CERT-2024-CS-001",
                "registration_number": "REG-2020-8841",
                "name": "Aarav Sharma",
                "date_of_birth": "1999-04-15",
                "institution": "National Institute of Technology",
                "qualification": "B.Tech in Computer Science",
                "document_type": "Academic",
                "issue_date": "2024-06-20",
                "expiry_date": None,
                "status": "Valid",
                "issuer_available": True,
                "qr_payload": "CERT-2024-CS-001|Aarav Sharma|REG-2020-8841",
            },
            {
                "certificate_number": "ID-IND-2024-001",
                "registration_number": "REG-2020-8841",
                "name": "Aarav Sharma",
                "date_of_birth": "1999-04-15",
                "institution": "National Identity Authority",
                "qualification": "National Identity Card",
                "document_type": "ID",
                "issue_date": "2022-01-10",
                "expiry_date": "2032-01-10",
                "status": "Valid",
                "issuer_available": True,
                "qr_payload": "ID-IND-2024-001|Aarav Sharma|REG-2020-8841",
            },
            {
                "certificate_number": "CERT-2023-EC-044",
                "registration_number": "REG-2019-4412",
                "name": "Priya Nair",
                "date_of_birth": "1998-09-22",
                "institution": "State University of Engineering",
                "qualification": "B.E. in Electronics",
                "document_type": "Academic",
                "issue_date": "2023-05-18",
                "expiry_date": None,
                "status": "Revoked",
                "issuer_available": True,
                "qr_payload": "CERT-2023-EC-044|Priya Nair|REG-2019-4412",
            },
            {
                "certificate_number": "EMP-2021-902",
                "registration_number": "EMP-ID-902",
                "name": "Rohan Verma",
                "date_of_birth": "1995-11-03",
                "institution": "Apex Systems Pvt Ltd",
                "qualification": "Senior Software Engineer",
                "document_type": "Employment",
                "issue_date": "2021-03-01",
                "expiry_date": "2025-03-01",
                "status": "Expired",
                "issuer_available": True,
                "qr_payload": "EMP-2021-902|Rohan Verma|EMP-ID-902",
            },
            {
                "certificate_number": "CERT-2022-ME-771",
                "registration_number": "REG-2018-7710",
                "name": "Meera Iyer",
                "date_of_birth": "1997-07-12",
                "institution": "Regional Technical College",
                "qualification": "B.Tech in Mechanical Engineering",
                "document_type": "Academic",
                "issue_date": "2022-07-01",
                "expiry_date": None,
                "status": "Valid",
                "issuer_available": False,  # Simulates offline issuer
                "qr_payload": "CERT-2022-ME-771|Meera Iyer|REG-2018-7710",
            },
        ]

        for rec in records:
            existing = (
                db.query(TrustedIssuerRecord)
                .filter_by(certificate_number=rec["certificate_number"])
                .first()
            )
            if not existing:
                db.add(TrustedIssuerRecord(**rec))
        db.commit()
        print(f"Seeded {len(records)} trusted issuer records.")
    finally:
        db.close()


def generate_sample_packets():
    # 1. Genuine Packet
    genuine_dir = SAMPLE_PACKETS_DIR / "genuine_packet"
    deg_fields = {
        "name": "Aarav Sharma",
        "date_of_birth": "1999-04-15",
        "certificate_number": "CERT-2024-CS-001",
        "registration_number": "REG-2020-8841",
        "institution": "National Institute of Technology",
        "qualification": "B.Tech in Computer Science",
        "issue_date": "2024-06-20",
        "expiry_date": "",
    }
    id_fields = {
        "name": "Aarav Sharma",
        "date_of_birth": "1999-04-15",
        "certificate_number": "ID-IND-2024-001",
        "registration_number": "REG-2020-8841",
        "institution": "National Identity Authority",
        "qualification": "National Identity Card",
        "issue_date": "2022-01-10",
        "expiry_date": "2032-01-10",
    }
    p1 = create_certificate_image(
        genuine_dir / "degree_certificate.png",
        "Degree Certificate",
        deg_fields,
        qr_payload="CERT-2024-CS-001|Aarav Sharma|REG-2020-8841",
    )
    p2 = create_certificate_image(
        genuine_dir / "national_id.png",
        "National Identity Card",
        id_fields,
        qr_payload="ID-IND-2024-001|Aarav Sharma|REG-2020-8841",
    )

    # Register genuine documents on blockchain
    for fpath, fields, dtype in [
        (p1, deg_fields, "Academic"),
        (p2, id_fields, "ID"),
    ]:
        raw = fpath.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        fhash = compute_fields_hash(fields)
        phash = compute_phash_safe(Image.open(fpath))
        existing_match = ledger.match_document(sha256_hash=sha)
        if not existing_match["matched"]:
            ledger.add_document_block(
                certificate_number=fields["certificate_number"],
                name=fields["name"],
                document_type=dtype,
                sha256_hash=sha,
                fields_hash=fhash,
                phash=phash,
                metadata={"source": "seed.py", "file": fpath.name},
            )

    # 2. Suspicious / Tampered Packet
    suspicious_dir = SAMPLE_PACKETS_DIR / "suspicious_packet"
    s1_fields = dict(deg_fields)
    s1_fields["name"] = "Arjun Malhotra"  # Mismatched name vs issuer & doc 2
    s1_fields["certificate_number"] = "CERT-2023-EC-044"  # Revoked cert
    create_certificate_image(
        suspicious_dir / "tampered_degree.png",
        "Degree Certificate (Copy)",
        s1_fields,
        qr_payload="CERT-2023-EC-044|Priya Nair|REG-2019-4412",
        tamper_box=True,
    )
    s2_fields = dict(id_fields)
    s2_fields["name"] = "Priya Nair"
    s2_fields["date_of_birth"] = "1998-09-22"
    create_certificate_image(
        suspicious_dir / "id_card.png",
        "National Identity Card",
        s2_fields,
        qr_payload="ID-IND-2024-001|Priya Nair|REG-2019-4412",
    )

    # 3. Manual Review Packet (offline issuer)
    manual_dir = SAMPLE_PACKETS_DIR / "manual_review_packet"
    m1_fields = {
        "name": "Meera Iyer",
        "date_of_birth": "1997-07-12",
        "certificate_number": "CERT-2022-ME-771",
        "registration_number": "REG-2018-7710",
        "institution": "Regional Technical College",
        "qualification": "B.Tech in Mechanical Engineering",
        "issue_date": "2022-07-01",
        "expiry_date": "",
    }
    create_certificate_image(
        manual_dir / "degree_offline_issuer.png",
        "Degree Certificate",
        m1_fields,
        qr_payload="CERT-2022-ME-771|Meera Iyer|REG-2018-7710",
    )
    print(f"Generated 3 sample test packets under {SAMPLE_PACKETS_DIR}")


if __name__ == "__main__":
    seed_database()
    generate_sample_packets()
