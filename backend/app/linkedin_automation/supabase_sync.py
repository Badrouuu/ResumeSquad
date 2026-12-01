"""
supabase_sync.py — Synchronisation Cloud temps réel vers Supabase PostgreSQL (API REST).
Zéro dépendance externe (urllib stdlib). Compatible clés sb_secret_... et JWT eyJ...
"""

import os
import json
import re
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple


class SupabaseSync:
    """Client REST léger pour synchroniser public.applications sur Supabase."""

    def __init__(self, url: Optional[str] = None, service_key: Optional[str] = None):
        self.raw_url = (url or os.getenv("SUPABASE_URL", "")).strip()
        self.service_key = (service_key or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")).strip()

        if not self.raw_url or not self.service_key:
            self._load_from_env_files()

        # Normalisation : accepte aussi bien https://xxx.supabase.co que https://xxx.supabase.co/rest/v1/
        clean_base = re.sub(r"/rest/v1/?$", "", self.raw_url.rstrip("/"))
        self.rest_endpoint = f"{clean_base}/rest/v1/applications" if clean_base.startswith("http") else ""

    def _load_from_env_files(self):
        env_candidates = [
            Path(__file__).resolve().parent.parent.parent / ".env",
            Path(__file__).resolve().parent.parent.parent.parent / ".env",
        ]
        for env_file in env_candidates:
            if not env_file.exists():
                continue
            try:
                with open(env_file, "r", encoding="utf-8") as f:
                    for line in f:
                        clean = line.strip()
                        if clean.startswith("SUPABASE_URL=") and not self.raw_url:
                            self.raw_url = clean.split("=", 1)[1].strip().strip("'\"")
                        elif clean.startswith("SUPABASE_SERVICE_ROLE_KEY=") and not self.service_key:
                            self.service_key = clean.split("=", 1)[1].strip().strip("'\"")
            except Exception:
                pass

    def is_configured(self) -> bool:
        return bool(self.rest_endpoint and self.service_key)

    def _headers(self, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        headers = {
            "apikey": self.service_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "ResumeSquadBot/2.0",
        }
        # Les clés legacy JWT (eyJ...) nécessitent Authorization: Bearer ; les clés sb_secret_... utilisent apikey
        if self.service_key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {self.service_key}"
        if extra:
            headers.update(extra)
        return headers

    @staticmethod
    def to_supabase_row(entry: Dict[str, Any]) -> Dict[str, Any]:
        """Normalise une entrée CRM (bot ou applications_history.json) vers le schéma public.applications."""
        company = str(entry.get("company") or "Entreprise").strip()
        title = str(entry.get("title") or "Stage IA").strip()
        raw_id = str(entry.get("id") or "").strip()
        if not raw_id:
            slug = re.sub(r"[^a-z0-9]+", "-", f"{company}-{title}".lower()).strip("-")[:60]
            raw_id = f"app-{slug}"

        raw_date = str(entry.get("date") or entry.get("appliedDate") or "").strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
            iso_date = f"{raw_date}T12:00:00Z"
        elif raw_date and "T" in raw_date:
            iso_date = raw_date
        else:
            iso_date = datetime.now(timezone.utc).isoformat()

        status = str(entry.get("status") or "en_attente").strip()
        mode = str(entry.get("mode") or ("manual" if status == "a_finaliser_manuellement" else "easy_apply")).strip()
        url = str(entry.get("url") or entry.get("jobUrl") or "").strip()
        portal_url = str(entry.get("portal_url") or entry.get("jobUrl") or url).strip()

        try:
            prio = int(entry.get("priority_score") or 7)
        except Exception:
            prio = 7

        return {
            "id": raw_id,
            "company": company,
            "title": title,
            "location": str(entry.get("location") or entry.get("country") or "").strip(),
            "url": url,
            "portal_url": portal_url,
            "status": status,
            "mode": mode,
            "cv_name": str(entry.get("cv_name") or "").strip(),
            "priority_score": max(1, min(10, prio)),
            "reason": str(entry.get("reason") or entry.get("notes") or "").strip()[:1000],
            "screenshot": str(entry.get("screenshot") or "").strip(),
            "date": iso_date,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }

    def upsert_application(self, entry: Dict[str, Any]) -> bool:
        """Insère ou met à jour une candidature unique dans Supabase."""
        ok, _, _ = self.upsert_applications_bulk([entry])
        return ok

    def upsert_applications_bulk(self, entries: List[Dict[str, Any]]) -> Tuple[bool, int, str]:
        """Upsert en lot vers Supabase (résolution de conflit par clé primaire id)."""
        if not self.is_configured():
            return False, 0, "Supabase non configuré"
        if not entries:
            return True, 0, "Aucune entrée"

        # Déduplication par id dans le lot (PostgREST refuse les doublons d'id dans un même batch)
        deduped: Dict[str, Dict[str, Any]] = {}
        for e in entries:
            row = self.to_supabase_row(e)
            deduped[row["id"]] = row
        payload_rows = list(deduped.values())

        try:
            req = urllib.request.Request(
                f"{self.rest_endpoint}?on_conflict=id",
                data=json.dumps(payload_rows, ensure_ascii=False).encode("utf-8"),
                headers=self._headers({"Prefer": "resolution=merge-duplicates,return=minimal"}),
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status in (200, 201, 204):
                    return True, len(payload_rows), "OK"
                return False, 0, f"HTTP {resp.status}"
        except urllib.error.HTTPError as he:
            err_body = he.read().decode("utf-8", errors="replace")[:300]
            return False, 0, f"HTTP {he.code}: {err_body}"
        except Exception as e:
            return False, 0, str(e)

    def fetch_all_applications(self, limit: int = 500) -> List[Dict[str, Any]]:
        """Récupère les candidatures enregistrées dans Supabase (triées de la plus récente à la plus ancienne)."""
        if not self.is_configured():
            return []
        try:
            req = urllib.request.Request(
                f"{self.rest_endpoint}?select=*&order=date.desc&limit={limit}",
                headers=self._headers(),
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    return data if isinstance(data, list) else []
        except Exception:
            pass
        return []
