"""Module 1: Preprocessing (OpenCV / Pillow / pdf2image)."""
from pathlib import Path
from typing import Dict, Any, List
import numpy as np
from PIL import Image

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

try:
    from pdf2image import convert_from_path
    HAS_PDF2IMAGE = True
except ImportError:
    HAS_PDF2IMAGE = False


def deskew_image(gray: np.ndarray) -> tuple[np.ndarray, float]:
    """Estimate skew angle using minAreaRect of inverted thresholded text."""
    if not HAS_CV2:
        return gray, 0.0
    coords = np.column_stack(np.where(gray < 200))
    if len(coords) < 50:
        return gray, 0.0
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    if abs(angle) < 0.3 or abs(angle) > 15:
        return gray, 0.0
    (h, w) = gray.shape[:2]
    center = (w // 2, h // 2)
    m = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(
        gray, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )
    return rotated, round(float(angle), 2)


def preprocess_document(file_path: Path, output_dir: Path) -> Dict[str, Any]:
    """
    Convert PDF pages to 300 DPI images, convert to 8-bit grayscale,
    deskew, denoise (3x3 Gaussian + bilateral), and sharpen via Otsu thresholding.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    suffix = file_path.suffix.lower()
    is_pdf = suffix == ".pdf"
    pages_rgb: List[Image.Image] = []

    if is_pdf:
        if HAS_PDF2IMAGE:
            pages_rgb = convert_from_path(str(file_path), dpi=300)
        else:
            raise RuntimeError("pdf2image is required to process PDF files.")
    else:
        img = Image.open(file_path).convert("RGB")
        # Standardize image DPI metadata to 300
        img.info["dpi"] = (300, 300)
        pages_rgb = [img]

    processed_paths: List[str] = []
    skew_angles: List[float] = []

    # Process first page as primary for OCR/ELA, save all pages
    primary_gray = None
    primary_thresh = None

    for idx, pil_img in enumerate(pages_rgb):
        np_rgb = np.array(pil_img)
        if HAS_CV2:
            gray = cv2.cvtColor(np_rgb, cv2.COLOR_RGB2GRAY)
            deskewed, angle = deskew_image(gray)
            denoised = cv2.GaussianBlur(deskewed, (3, 3), 0)
            denoised = cv2.bilateralFilter(denoised, 5, 40, 40)
            _, thresh = cv2.threshold(
                denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
            )
            skew_angles.append(angle)
            out_path = output_dir / f"{file_path.stem}_page{idx + 1}_clean.png"
            cv2.imwrite(str(out_path), thresh)
            processed_paths.append(str(out_path))
            if idx == 0:
                primary_gray = deskewed
                primary_thresh = thresh
        else:
            gray_pil = pil_img.convert("L")
            out_path = output_dir / f"{file_path.stem}_page{idx + 1}_clean.png"
            gray_pil.save(out_path, dpi=(300, 300))
            processed_paths.append(str(out_path))
            skew_angles.append(0.0)
            if idx == 0:
                primary_gray = np.array(gray_pil)
                primary_thresh = primary_gray

    return {
        "is_pdf": is_pdf,
        "page_count": len(pages_rgb),
        "processed_paths": processed_paths,
        "primary_clean_path": processed_paths[0],
        "skew_angles": skew_angles,
        "dpi": 300,
        "primary_image_rgb": pages_rgb[0],
        "primary_gray": primary_gray,
        "primary_thresh": primary_thresh,
    }
