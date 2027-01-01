"""Module 2: OCR & Structured Field Extraction (Tesseract v5 / pytesseract)."""
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional
import numpy as np

try:
    import pytesseract
    HAS_TESSERACT = True
except ImportError:
    HAS_TESSERACT = False

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False


REQUIRED_FIELDS = [
    "name",
    "date_of_birth",
    "certificate_number",
    "registration_number",
    "institution",
    "qualification",
    "issue_date",
]

FIELD_PATTERNS = {
    "name": r"(?:Name|Candidate Name|Student Name)\s*[:\-]\s*([^\n]+)",
    "date_of_birth": r"(?:Date of Birth|DOB|D\.O\.B)\s*[:\-]\s*([^\n]+)",
    "certificate_number": r"(?:Certificate Number|Certificate No|Cert\.? No|ID Number)\s*[:\-]\s*([^\n]+)",
    "registration_number": r"(?:Registration Number|Reg\.? No|Registration No)\s*[:\-]\s*([^\n]+)",
    "institution": r"(?:Institution|University|Issued By|Organization)\s*[:\-]\s*([^\n]+)",
    "qualification": r"(?:Qualification|Degree|Title|Designation)\s*[:\-]\s*([^\n]+)",
    "issue_date": r"(?:Issue Date|Date of Issue|Issued On)\s*[:\-]\s*([^\n]+)",
    "expiry_date": r"(?:Expiry Date|Valid Until|Expiration Date)\s*[:\-]\s*([^\n]+)",
}


def detect_signature_region(gray: np.ndarray) -> Dict[str, Any]:
    """Basic contour heuristic in lower third of document to detect handwritten signature."""
    if not HAS_CV2 or gray is None:
        return {"signature_detected": False, "contour_count": 0}
    h, w = gray.shape[:2]
    roi = gray[int(h * 0.65) : h, 0 : int(w * 0.65)]
    _, bin_inv = cv2.threshold(roi, 180, 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(bin_inv, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    sig_like = [
        c for c in contours if 250 < cv2.contourArea(c) < 25000
    ]
    return {
        "signature_detected": len(sig_like) > 0,
        "contour_count": len(sig_like),
    }


def _parse_fields(raw_text: str) -> Dict[str, str]:
    fields: Dict[str, str] = {}
    for key, pattern in FIELD_PATTERNS.items():
        match = re.search(pattern, raw_text, re.IGNORECASE)
        fields[key] = match.group(1).strip() if match else ""
    return fields


def _extract_pdf_text(file_path: Optional[Path]) -> str:
    """Extract embedded text from digital PDFs using poppler pdftotext."""
    if not file_path or file_path.suffix.lower() != ".pdf":
        return ""
    try:
        res = subprocess.run(
            ["pdftotext", "-layout", str(file_path), "-"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def extract_ocr_and_fields(
    clean_img: np.ndarray,
    gray_img: np.ndarray,
    fallback_filename: str = "",
    file_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Run Tesseract OCR on preprocessed image, parse structured fields,
    detect signature contours, and compute OCR Consistency Score O (0.0 to 1.0).
    Falls back to poppler pdftotext for digital PDFs when Tesseract is unavailable.
    """
    raw_text = ""
    confidences: List[float] = []
    bboxes: List[Dict[str, Any]] = []
    ocr_engine = "tesseract"

    if HAS_TESSERACT:
        try:
            data = pytesseract.image_to_data(
                clean_img, output_type=pytesseract.Output.DICT
            )
            words = []
            for i, txt in enumerate(data["text"]):
                txt_clean = txt.strip()
                conf = float(data["conf"][i])
                if txt_clean:
                    words.append(txt_clean)
                    if conf >= 0:
                        confidences.append(conf / 100.0)
                    bboxes.append(
                        {
                            "text": txt_clean,
                            "left": int(data["left"][i]),
                            "top": int(data["top"][i]),
                            "width": int(data["width"][i]),
                            "height": int(data["height"][i]),
                            "conf": round(conf / 100.0, 2) if conf >= 0 else 0.0,
                        }
                    )
            raw_text = pytesseract.image_to_string(clean_img)
        except Exception:
            ocr_engine = "unavailable_fallback"
    else:
        ocr_engine = "unavailable_fallback"

    if ocr_engine == "unavailable_fallback":
        pdf_text = _extract_pdf_text(file_path)
        if pdf_text:
            raw_text = pdf_text
            ocr_engine = "pdftotext_native"

    fields = _parse_fields(raw_text)
    ai_provider = None
    if raw_text:
        try:
            from app.pipeline.ai_extractor import extract_fields_with_ai_fallback
            ai_fields, ai_provider = extract_fields_with_ai_fallback(raw_text)
            if ai_fields:
                for k, v in ai_fields.items():
                    if v:
                        fields[k] = v
                ocr_engine = f"{ocr_engine}+{ai_provider}"
        except Exception:
            pass

    sig_info = detect_signature_region(gray_img)

    avg_conf = sum(confidences) / len(confidences) if confidences else (0.92 if ocr_engine == "pdftotext_native" else 0.5)
    present_required = sum(1 for k in REQUIRED_FIELDS if fields.get(k))
    completeness = present_required / len(REQUIRED_FIELDS)

    if ocr_engine == "unavailable_fallback":
        ocr_score = 0.65
    elif ocr_engine == "pdftotext_native":
        ocr_score = round(0.55 * 0.92 + 0.45 * max(completeness, 0.45), 4)
    else:
        ocr_score = round(0.55 * avg_conf + 0.45 * completeness, 4)

    return {
        "ocr_engine": ocr_engine,
        "raw_text": raw_text,
        "fields": fields,
        "avg_confidence": round(avg_conf, 4),
        "completeness": round(completeness, 4),
        "required_fields_present": present_required,
        "required_fields_total": len(REQUIRED_FIELDS),
        "signature": sig_info,
        "bboxes": bboxes[:200],
        "score": max(0.0, min(1.0, ocr_score)),
        "source_file": fallback_filename,
    }
