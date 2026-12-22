# -*- coding: utf-8 -*-
"""Local archive: applied records + a daily snapshot file (JSON)."""
from __future__ import annotations

import json
import time
from pathlib import Path

from .config import repo_root


class Archive:
    def __init__(self, root: Path | None = None, subdir: str = "data"):
        self.root = Path(root or repo_root())
        self.dir = self.root / subdir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.store_path = self.dir / "applied.json"
        self.store = self._load()

    def _load(self) -> dict:
        if self.store_path.exists():
            try:
                data = json.loads(self.store_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("records"), dict):
                    return data
            except Exception:  # noqa: BLE001
                pass
        return {"records": {}, "updated": ""}

    def save(self) -> None:
        self.store["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.store_path.write_text(json.dumps(self.store, ensure_ascii=False, indent=2), encoding="utf-8")

    @property
    def records(self) -> dict:
        return self.store["records"]

    def record(self, card, active: str, status: str = "applied") -> None:
        self.records[card.id] = {
            "title": card.name,
            "company": card.company,
            "salary": card.salary,
            "url": f"https://www.zhipin.com/job_detail/{card.id}.html",
            "status": status,
            "active": active,
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        self.save()

    def today_count(self, day: str | None = None) -> int:
        day = day or time.strftime("%Y-%m-%d")
        return sum(
            1 for v in self.records.values()
            if str(v.get("at", "")).startswith(day) and v.get("status") == "applied"
        )

    def export_day(self, day: str | None = None) -> Path:
        day = day or time.strftime("%Y-%m-%d")
        rows = [
            v for v in self.records.values()
            if str(v.get("at", "")).startswith(day) and v.get("status") == "applied"
        ]
        rows.sort(key=lambda v: v.get("at", ""))
        out = self.dir / "runs" / f"applied_{day}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps({"day": day, "count": len(rows), "items": rows}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return out
