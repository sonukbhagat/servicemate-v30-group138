import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PHONE_RE = re.compile(r"\b\d{10}\b")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


class EventLogger:
    def __init__(self, log_path: str = "logs/final_eval_log.jsonl", pii_names: list[str] | None = None):
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.pii_names = [n for n in (pii_names or []) if n]

    def _redact_str(self, text: str) -> str:
        text = PHONE_RE.sub("[REDACTED_PHONE]", text)
        text = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
        for name in self.pii_names:
            text = re.sub(re.escape(name), "[REDACTED_NAME]", text, flags=re.IGNORECASE)
        return text

    def _sanitize(self, obj: Any) -> Any:
        if isinstance(obj, str):
            return self._redact_str(obj)
        if isinstance(obj, dict):
            return {k: self._sanitize(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._sanitize(v) for v in obj]
        return obj

    def log(self, event: dict[str, Any]) -> None:
        record = {
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            **self._sanitize(event),
        }
        if "customer_id" in record and record["customer_id"]:
            cid = str(record["customer_id"])
            record["customer_hash"] = hashlib.sha256(cid.encode()).hexdigest()[:10]
            record.pop("customer_id", None)

        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
