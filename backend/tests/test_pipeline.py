import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.blockchain import BlockchainLedger
from app.pipeline.consistency import analyze_consistency
from app.scoring import compute_verification_score


class TestVerificationPipeline(unittest.TestCase):
    def test_verified_score_and_weights(self):
        res = compute_verification_score(0.95, 0.95, 1.0, 1.0, 1.0, 0.90)
        self.assertEqual(res["decision"], "VERIFIED")
        self.assertGreaterEqual(res["trust_score"], 80.0)
        self.assertAlmostEqual(res["trust_score"] + res["risk_score"], 100.0, places=2)
        self.assertEqual(res["audit_status"], "OK")

    def test_issuer_unavailable_redistributes_weight(self):
        res = compute_verification_score(0.9, 0.9, None, 0.9, 0.9, 0.9, issuer_unavailable=True)
        self.assertEqual(res["audit_status"], "Issuer_Record_Unavailable")
        self.assertEqual(res["weights_used"]["I"], 0.0)
        total_weight = sum(res["weights_used"].values())
        self.assertAlmostEqual(total_weight, 1.0, places=4)
        self.assertEqual(res["decision"], "VERIFIED")

    def test_contradiction_forces_manual_review(self):
        # High TS overall (85), but one module is 0.0 => strong contradiction
        res = compute_verification_score(1.0, 1.0, 1.0, 1.0, 1.0, 0.0)
        self.assertEqual(res["decision"], "MANUAL REVIEW")
        self.assertTrue(res["contradiction_detected"])

    def test_suspicious_threshold(self):
        res = compute_verification_score(0.3, 0.2, 0.0, 0.2, 0.2, 0.3)
        self.assertEqual(res["decision"], "SUSPICIOUS")
        self.assertLess(res["trust_score"], 50.0)

    def test_consistency_detects_name_mismatch(self):
        docs = [
            {
                "filename": "degree.png",
                "fields": {"name": "Arjun Malhotra", "date_of_birth": "1999-04-15", "registration_number": "REG-1"},
            },
            {
                "filename": "id.png",
                "fields": {"name": "Priya Nair", "date_of_birth": "1998-09-22", "registration_number": "REG-1"},
            },
        ]
        res = analyze_consistency(docs)
        self.assertTrue(any("CROSS_DOC_MISMATCH_NAME" in f for f in res["flags"]))
        self.assertTrue(any("CROSS_DOC_MISMATCH_DATE_OF_BIRTH" in f for f in res["flags"]))

    def test_blockchain_integrity_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger_file = Path(tmp) / "ledger.json"
            bc = BlockchainLedger(path=ledger_file)
            bc.add_document_block(
                certificate_number="CERT-TEST-1",
                name="Test User",
                document_type="Academic",
                sha256_hash="abc123",
            )
            self.assertTrue(bc.verify_chain_integrity()["valid"])
            # Tamper with the ledger file
            content = ledger_file.read_text(encoding="utf-8").replace("abc123", "tampered999")
            ledger_file.write_text(content, encoding="utf-8")
            self.assertFalse(bc.verify_chain_integrity()["valid"])


if __name__ == "__main__":
    unittest.main()
