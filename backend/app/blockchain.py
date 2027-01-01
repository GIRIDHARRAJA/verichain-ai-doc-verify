import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from app.config import LEDGER_PATH


def _sha256_str(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _hamming_distance_hex(h1: Optional[str], h2: Optional[str]) -> Optional[int]:
    if not h1 or not h2 or len(h1) != len(h2):
        return None
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
    except ValueError:
        return None


class BlockchainLedger:
    """Tamper-evident local blockchain ledger persisted in JSON."""

    def __init__(self, path: Path = LEDGER_PATH):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._init_genesis()

    def _compute_block_hash(self, block: Dict[str, Any]) -> str:
        payload = {
            "index": block["index"],
            "timestamp": block["timestamp"],
            "previous_hash": block["previous_hash"],
            "data": block["data"],
        }
        return _sha256_str(json.dumps(payload, sort_keys=True))

    def _init_genesis(self) -> None:
        genesis = {
            "index": 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "previous_hash": "0" * 64,
            "data": {
                "type": "GENESIS",
                "message": "AI Multi-Document Verification Ledger Initialized",
            },
        }
        genesis["block_hash"] = self._compute_block_hash(genesis)
        self._write_chain([genesis])

    def _read_chain(self) -> List[Dict[str, Any]]:
        if not self.path.exists():
            self._init_genesis()
        with open(self.path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write_chain(self, chain: List[Dict[str, Any]]) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(chain, f, indent=2)

    def get_chain(self) -> List[Dict[str, Any]]:
        return self._read_chain()

    def add_document_block(
        self,
        certificate_number: str,
        name: str,
        document_type: str,
        sha256_hash: str,
        fields_hash: Optional[str] = None,
        phash: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        chain = self._read_chain()
        prev = chain[-1]
        block = {
            "index": prev["index"] + 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "previous_hash": prev["block_hash"],
            "data": {
                "type": "DOCUMENT_REGISTRATION",
                "certificate_number": certificate_number,
                "name": name,
                "document_type": document_type,
                "sha256_hash": sha256_hash,
                "fields_hash": fields_hash,
                "phash": phash,
                "metadata": metadata or {},
            },
        }
        block["block_hash"] = self._compute_block_hash(block)
        chain.append(block)
        self._write_chain(chain)
        return block

    def verify_chain_integrity(self) -> Dict[str, Any]:
        chain = self._read_chain()
        for i, block in enumerate(chain):
            expected_hash = self._compute_block_hash(block)
            if block.get("block_hash") != expected_hash:
                return {
                    "valid": False,
                    "broken_at_index": i,
                    "reason": f"Block {i} hash mismatch (ledger tampered).",
                    "block_count": len(chain),
                }
            if i > 0 and block.get("previous_hash") != chain[i - 1].get("block_hash"):
                return {
                    "valid": False,
                    "broken_at_index": i,
                    "reason": f"Block {i} previous_hash link broken.",
                    "block_count": len(chain),
                }
        return {
            "valid": True,
            "block_count": len(chain),
            "latest_hash": chain[-1]["block_hash"] if chain else None,
        }

    def match_document(
        self,
        sha256_hash: str,
        fields_hash: Optional[str] = None,
        phash: Optional[str] = None,
        certificate_number: Optional[str] = None,
        is_digital_pdf: bool = False,
    ) -> Dict[str, Any]:
        chain = self._read_chain()
        doc_blocks = [
            b for b in chain if b.get("data", {}).get("type") == "DOCUMENT_REGISTRATION"
        ]

        # 1. Exact SHA-256 match
        for block in reversed(doc_blocks):
            data = block["data"]
            if data.get("sha256_hash") == sha256_hash:
                return {
                    "matched": True,
                    "match_type": "EXACT_SHA256",
                    "score": 1.0,
                    "block_index": block["index"],
                    "block_hash": block["block_hash"],
                    "timestamp": block["timestamp"],
                    "certificate_number": data.get("certificate_number"),
                    "phash_distance": 0 if phash and data.get("phash") == phash else None,
                }

        # 2. Two-tier hash match for scans/images (fields_hash + pHash)
        best_partial = None
        for block in reversed(doc_blocks):
            data = block["data"]
            fields_match = bool(fields_hash and data.get("fields_hash") == fields_hash)
            dist = _hamming_distance_hex(phash, data.get("phash"))
            cert_match = bool(
                certificate_number
                and data.get("certificate_number", "").strip().upper()
                == certificate_number.strip().upper()
            )

            if fields_match and dist is not None and dist <= 10:
                return {
                    "matched": True,
                    "match_type": "TWO_TIER_EXACT",
                    "score": 0.96,
                    "block_index": block["index"],
                    "block_hash": block["block_hash"],
                    "timestamp": block["timestamp"],
                    "certificate_number": data.get("certificate_number"),
                    "phash_distance": dist,
                }

            if fields_match and (dist is None or dist <= 20):
                score = 0.80 if dist is None else max(0.55, 0.90 - dist * 0.015)
                if best_partial is None or score > best_partial["score"]:
                    best_partial = {
                        "matched": True,
                        "match_type": "FIELDS_HASH_MATCH_PHASH_DRIFT",
                        "score": round(score, 3),
                        "block_index": block["index"],
                        "block_hash": block["block_hash"],
                        "timestamp": block["timestamp"],
                        "certificate_number": data.get("certificate_number"),
                        "phash_distance": dist,
                    }
            elif cert_match and not is_digital_pdf:
                # Certificate exists on chain, but hashes differ -> likely tampered
                if best_partial is None:
                    best_partial = {
                        "matched": False,
                        "match_type": "HASH_MISMATCH_FOR_REGISTERED_CERT",
                        "score": 0.15,
                        "block_index": block["index"],
                        "block_hash": block["block_hash"],
                        "timestamp": block["timestamp"],
                        "certificate_number": data.get("certificate_number"),
                        "phash_distance": dist,
                    }

        if best_partial:
            return best_partial

        return {
            "matched": False,
            "match_type": "NOT_FOUND_ON_CHAIN",
            "score": 0.35 if not is_digital_pdf else 0.25,
            "block_index": None,
            "block_hash": None,
            "timestamp": None,
            "certificate_number": certificate_number,
            "phash_distance": None,
        }


ledger = BlockchainLedger()
