"""3-Tier AI Field Extraction Fallback Chain: Gemini -> OpenAI -> Groq."""
import json
import re
import urllib.request
from typing import Dict, Optional, Tuple
from app.config import GEMINI_API_KEY, OPENAI_API_KEY, GROQ_API_KEY

PROMPT_TEMPLATE = """Extract structured certificate fields from the text below and return ONLY valid JSON with these exact keys (use "" if missing):
{{
  "name": "",
  "date_of_birth": "",
  "certificate_number": "",
  "registration_number": "",
  "institution": "",
  "qualification": "",
  "issue_date": "",
  "expiry_date": ""
}}

Document Text:
{text}
"""


def _parse_json_response(content: str) -> Optional[Dict[str, str]]:
    if not content:
        return None
    cleaned = content.strip()
    # Strip markdown code fences if present
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
        if not isinstance(data, dict):
            return None
        keys = [
            "name",
            "date_of_birth",
            "certificate_number",
            "registration_number",
            "institution",
            "qualification",
            "issue_date",
            "expiry_date",
        ]
        return {k: str(data.get(k, "") or "").strip() for k in keys}
    except Exception:
        return None


def _call_json_api(url: str, payload: dict, headers: dict, timeout: int = 15) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extract_with_gemini(text: str) -> Optional[Dict[str, str]]:
    if not GEMINI_API_KEY:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": PROMPT_TEMPLATE.format(text=text[:6000])}]}],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }
    data = _call_json_api(url, payload, {"Content-Type": "application/json"})
    content = (
        data.get("candidates", [{}])[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
    )
    return _parse_json_response(content)


def _extract_with_openai(text: str) -> Optional[Dict[str, str]]:
    if not OPENAI_API_KEY:
        return None
    url = "https://api.openai.com/v1/chat/completions"
    payload = {
        "model": "gpt-4o-mini",
        "temperature": 0.0,
        "messages": [{"role": "user", "content": PROMPT_TEMPLATE.format(text=text[:6000])}],
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {OPENAI_API_KEY}",
    }
    data = _call_json_api(url, payload, headers)
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    return _parse_json_response(content)


def _extract_with_groq(text: str) -> Optional[Dict[str, str]]:
    if not GROQ_API_KEY:
        return None
    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": "llama-3.1-8b-instant",
        "temperature": 0.0,
        "messages": [{"role": "user", "content": PROMPT_TEMPLATE.format(text=text[:6000])}],
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {GROQ_API_KEY}",
    }
    data = _call_json_api(url, payload, headers)
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    return _parse_json_response(content)


def extract_fields_with_ai_fallback(raw_text: str) -> Tuple[Optional[Dict[str, str]], Optional[str]]:
    """Try Gemini -> OpenAI -> Groq in order. Returns (fields, provider_name)."""
    if not raw_text or len(raw_text.strip()) < 15:
        return None, None
    for name, fn in [
        ("gemini", _extract_with_gemini),
        ("openai", _extract_with_openai),
        ("groq", _extract_with_groq),
    ]:
        try:
            fields = fn(raw_text)
            if fields and any(fields.values()):
                return fields, name
        except Exception:
            continue
    return None, None
