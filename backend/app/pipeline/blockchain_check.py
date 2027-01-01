"""Module 6: Blockchain Integrity Check."""
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List
from PIL import Image
from app.blockchain import ledger


def compute_sha256_file(file_path: Path) -> str:
    return hashlib.sha256(file_path.read_bytes()).hexdigest()


def compute_fields_hash(fields: Dict[str, str]) -> str:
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


def compute_phash(img: Image.Image) -> str:
    try:
        import imagehash
        return str(imagehash.phash(img))
    except ImportError:
        small = img.convert("L").resize((8, 8))
        pixels = list(small.getdata())
        avg = sum(pixels) / len(pixels)
        bits = "".join("1" if p > avg else "0" for p in pixels)
        return f"{int(bits, 2):016x}"


def check_blockchain_integrity(
    file_path: Path,
    clean_img_pil: Image.Image,
    fields: Dict[str, str],
    is_digital_pdf: bool,
) -> Dict[str, Any]:
    sha256_hash = compute_sha256_file(file_path)
    fields_hash = compute_fields_hash(fields)
    phash = compute_phash(clean_img_pil)
    cert_no = (fields.get("certificate_number") or "").strip() or None

    match = ledger.match_document(
        sha256_hash=sha256_hash,
        fields_hash=fields_hash,
        phash=phash,
        certificate_number=cert_no,
        is_digital_pdf=is_digital_pdf,
    )
    chain_integrity = ledger.verify_chain_integrity()

    flags: List[str] = []
    if not chain_integrity["valid"]:
        flags.append(f"BLOCKCHAIN_LEDGER_TAMPERED: {chain_integrity.get('reason')}")
    elif not match["matched"] and match["match_type"] == "HASH_MISMATCH_FOR_REGISTERED_CERT":
        flags.append(f"BLOCKCHAIN_HASH_STATUS: {match['match_type']}")

    return {
        "score": round(match["score"], 4),
        "sha256_hash": sha256_hash,
        "fields_hash": fields_hash,
        "phash": phash,
        "match": match,
        "chain_integrity": chain_integrity,
        "flags": flags,
    }
