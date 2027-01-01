import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:password@localhost:5432/doc_verify_db",
)
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
HEATMAP_DIR = Path(os.getenv("HEATMAP_DIR", str(BASE_DIR / "uploads" / "heatmaps")))
LEDGER_PATH = Path(os.getenv("LEDGER_PATH", str(BASE_DIR / "data" / "blockchain_ledger.json")))
SAMPLE_PACKETS_DIR = Path(
    os.getenv("SAMPLE_PACKETS_DIR", str(BASE_DIR / "data" / "sample_packets"))
)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

for directory in (UPLOAD_DIR, HEATMAP_DIR, LEDGER_PATH.parent, SAMPLE_PACKETS_DIR):
    directory.mkdir(parents=True, exist_ok=True)
