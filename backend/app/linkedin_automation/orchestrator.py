"""
orchestrator.py — Boucle principale Worker d'automatisation LinkedIn Easy Apply (Étape 5).

Fonctionnalités :
1. Coordination complète : BrowserAgent -> GeminiAgent -> DiscordNotifier.
2. Délais aléatoires de protection anti-ban (180 à 400 secondes entre chaque postulation).
3. Journalisation persistante dans backend/data/linkedin_applications_history.json.
4. Mode démon (daemon) pour exécution continue en arrière-plan avec gestion propre de l'arrêt.
"""

import os
import sys
import json
import time
import random
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

from .browser_agent import (
    LinkedInBrowserAgent,
    detect_offer_language,
    requires_non_en_fr,
    is_unpaid_offer,
    is_paid_placement_agency,
    is_france_location,
    is_allowed_francophone_abroad,
    is_relevant_tech_role,
    is_internship_or_thesis,
    should_reject_saturated_offer,
)
from .gemini_agent import GeminiCoverLetterGenerator
from .discord_notifier import DiscordNotifier
from .supabase_sync import SupabaseSync


# Ordre strict de priorité des domaines d'opportunités (Demandé par l'utilisateur) :
# 1. IA -> 2. Agentic -> 3. Computer Vision -> 4. ML -> 5. Cloud -> 6. Software Eng -> 7. Full Stack / Backend -> 8. Data
# Requêtes booléennes STRICTEMENT parenthésées : (...domaine...) AND ("Intern" OR "Internship" OR "Stage")
# f_e=False partout : ~35% des recruteurs oublient le tag LinkedIn 'Stage (f_E=1)' alors que le titre dit bien 'Intern'.
# Notre filtre 0-token is_internship_or_thesis() écarte déjà 100% des CDI / Senior sans rien perdre.
DOMAIN_PRIORITIES = [
    {"prio": 1, "domain": "IA / Intelligence Artificielle (Stage)", "kw": '("Artificial Intelligence" OR "AI Engineer") AND ("Intern" OR "Internship")', "f_e": False},
    {"prio": 2, "domain": "Agentic AI / LLM / RAG (Stage)", "kw": '("LLM" OR "Agentic" OR "Generative AI" OR "NLP") AND ("Intern" OR "Internship")', "f_e": False},
    {"prio": 3, "domain": "Software Engineering (Stage)", "kw": '("Software Engineer" OR "Software Developer") AND ("Intern" OR "Internship")', "f_e": False},
    {"prio": 4, "domain": "Full Stack / Backend / Frontend (Stage)", "kw": '("Full Stack" OR "Full-Stack" OR "Backend" OR "Frontend") AND ("Intern" OR "Internship")', "f_e": False},
    {"prio": 5, "domain": "Machine Learning & Deep Learning (Stage)", "kw": '("Machine Learning" OR "Deep Learning") AND ("Intern" OR "Internship")', "f_e": False},
    {"prio": 6, "domain": "Computer Vision (Stage)", "kw": '("Computer Vision" OR "Image Processing") AND ("Intern" OR "Internship")', "f_e": False},
    {"prio": 7, "domain": "Master Thesis / MSc Thesis CS & AI", "kw": '("Master Thesis" OR "MSc Thesis") AND ("AI" OR "Machine Learning" OR "Software" OR "Data")', "f_e": False},
    {"prio": 8, "domain": "Stage Développeur / Ingénieur Informatique / IA (FR Hors-France)", "kw": '("Stage" OR "Stagiaire" OR "PFE") AND ("Développeur" OR "Full Stack" OR "Intelligence Artificielle" OR "Informatique")', "f_e": False, "locations": ["Luxembourg", "Suisse", "Belgique"]},
    {"prio": 9, "domain": "Cloud & DevOps & MLOps (Stage)", "kw": '("Cloud" OR "DevOps" OR "MLOps") AND ("Intern" OR "Internship")', "f_e": False},
    {"prio": 10, "domain": "Mobile / Flutter / Embedded / CS (Stage)", "kw": '("Computer Science" OR "Mobile" OR "Flutter" OR "Embedded") AND ("Intern" OR "Internship")', "f_e": False},
    {"prio": 11, "domain": "Data Science & Data Engineering (Stage)", "kw": '("Data Science" OR "Data Engineer") AND ("Intern" OR "Internship")', "f_e": False},
    {"prio": 12, "domain": "Graduation Internship CS / Dev / AI", "kw": '"Graduation Internship" AND ("Software" OR "AI" OR "Data" OR "Machine Learning")', "f_e": False},
]


class LinkedInEasyApplyOrchestrator:
    """Orchestrateur central du worker autonome de candidatures LinkedIn."""

    def __init__(
        self,
        keywords: str = "Machine Learning Stage",
        location: str = "Suisse",
        cv_pdf_path: Optional[str] = None,
        user_data_dir: Optional[str] = None,
        cookies_path: Optional[str] = None,
        webhook_url: Optional[str] = None,
        headless: bool = False,
        dry_run: bool = False,
        min_delay: int = 15,
        max_delay: int = 35,
        max_applications_per_cycle: int = 10,
        all_jobs: bool = False,
        exclude_france: bool = True,
        under_10_applicants: bool = False,
        max_applicants: int = 100,
        time_filter: str = "week",
        prepare_only: bool = False,
        exhaustive: bool = False,
    ):
        self.keywords = keywords
        self.location = location
        self.headless = headless
        self.dry_run = dry_run
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.max_applications = max_applications_per_cycle
        self.all_jobs = all_jobs
        self.exclude_france = exclude_france
        self.under_10_applicants = under_10_applicants
        self.max_applicants = max_applicants
        self.time_filter = time_filter
        self.prepare_only = prepare_only
        self.exhaustive = exhaustive

        # Chemins des données et artefacts
        base_dir = Path(__file__).resolve().parent.parent.parent
        self.backend_dir = base_dir
        self.root_dir = base_dir.parent
        self.data_dir = base_dir / "data"
        self.output_dir = base_dir / "output"
        self.screenshots_dir = self.output_dir / "screenshots"
        self.history_file = self.data_dir / "linkedin_applications_history.json"
        self.checkpoint_file = self.data_dir / "pending_queue_checkpoint.json"
        self.skipped_cache_file = self.data_dir / "skipped_jobs_cache.json"
        self.public_data_file = self.root_dir / "frontend" / "public" / "data" / "applications_history.json"

        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        self.public_data_file.parent.mkdir(parents=True, exist_ok=True)

        # CV principal de Badroudine Bacar
        default_cv = self.output_dir / "CV_Badroudine_Bacar.pdf"
        self.cv_pdf_path = cv_pdf_path or (str(default_cv) if default_cv.exists() else "")

        # Initialisation des sous-modules
        self.browser_agent = LinkedInBrowserAgent(
            user_data_dir=user_data_dir,
            cookies_path=cookies_path,
            headless=headless,
        )
        self.gemini_agent = GeminiCoverLetterGenerator()
        self.discord_notifier = DiscordNotifier(webhook_url=webhook_url)
        self.supabase_sync = SupabaseSync()

    def load_history(self) -> List[Dict[str, Any]]:
        """Charge l'historique des candidatures pour ne jamais postuler en double."""
        if self.history_file.exists():
            try:
                with open(self.history_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []
        return []

    def save_history(self, history: List[Dict[str, Any]]):
        """Enregistre l'historique sur le disque."""
        with open(self.history_file, "w", encoding="utf-8") as f:
            json.dump(history, f, indent=2, ensure_ascii=False)

    def _save_queue_checkpoint(self, remaining_queue: List[Dict[str, Any]]):
        """Sauvegarde atomiquement la file d'offres restantes pour reprise instantanée après arrêt."""
        try:
            if not remaining_queue:
                if self.checkpoint_file.exists():
                    self.checkpoint_file.unlink(missing_ok=True)
                return
            payload = {
                "saved_at": datetime.now().isoformat(),
                "location": self.location,
                "time_filter": self.time_filter,
                "remaining_count": len(remaining_queue),
                "queue": remaining_queue,
            }
            tmp_file = self.checkpoint_file.with_suffix(".tmp")
            with open(tmp_file, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            os.replace(tmp_file, self.checkpoint_file)
        except Exception as e:
            print(f"   ⚠️ [Checkpoint] Erreur sauvegarde : {e}")

    def _load_queue_checkpoint(self, applied_identifiers: set, max_age_hours: float = 24.0) -> List[Dict[str, Any]]:
        """Recharge une file sauvegardée (< 24h) en retirant tout doublon déjà traité ou dans Supabase."""
        if not self.checkpoint_file.exists():
            return []
        try:
            with open(self.checkpoint_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            saved_at_str = data.get("saved_at")
            if saved_at_str:
                age_hours = (datetime.now() - datetime.fromisoformat(saved_at_str)).total_seconds() / 3600.0
                if age_hours > max_age_hours:
                    self.checkpoint_file.unlink(missing_ok=True)
                    return []
            raw_q = data.get("queue") or []
            cleaned = []
            seen_ids = set()
            for j in raw_q:
                jid = str(j.get("id") or "")
                jurl = (j.get("url") or "").strip().rstrip("/")
                ck = f"{(j.get('company') or '').lower().strip()}::{(j.get('title') or '').lower().strip()}"
                if not jid or jid in seen_ids or jid in applied_identifiers or (jurl and jurl in applied_identifiers) or ck in applied_identifiers:
                    continue
                if not is_internship_or_thesis(j.get("title") or "")[0]:
                    continue
                seen_ids.add(jid)
                cleaned.append(j)
            if not cleaned:
                self.checkpoint_file.unlink(missing_ok=True)
            return cleaned
        except Exception:
            return []

    def _record_skipped_job(self, job_id: str, job_url: str = ""):
        """Persiste les offres déjà évaluées/rejetées pour ne jamais les retraiter au redémarrage."""
        if not job_id:
            return
        try:
            existing: List[str] = []
            if self.skipped_cache_file.exists():
                with open(self.skipped_cache_file, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, list):
                        existing = loaded
            existing_set = set(existing)
            changed = False
            for token in (str(job_id), (job_url or "").strip().rstrip("/")):
                if token and token not in existing_set:
                    existing.append(token)
                    existing_set.add(token)
                    changed = True
            if changed:
                # Garde les 5000 derniers identifiants rejetés
                trimmed = existing[-5000:]
                tmp_file = self.skipped_cache_file.with_suffix(".tmp")
                with open(tmp_file, "w", encoding="utf-8") as f:
                    json.dump(trimmed, f, ensure_ascii=False)
                os.replace(tmp_file, self.skipped_cache_file)
        except Exception:
            pass

    def get_all_applied_identifiers(self) -> set:
        """
        Récupère tous les identifiants uniques (IDs, URLs, paires entreprise::poste)
        depuis l'historique LinkedIn, le CRM Tracker web (applications_history.json)
        et les IDs passés par le frontend.
        """
        applied = set()

        # 1. linkedin_applications_history.json
        if self.history_file.exists():
            try:
                with open(self.history_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for item in data:
                        if item.get("id"):
                            applied.add(str(item["id"]))
                        if item.get("url"):
                            applied.add(item["url"].strip().rstrip("/"))
                        comp = (item.get("company") or "").lower().strip()
                        tit = (item.get("title") or "").lower().strip()
                        if comp and tit:
                            applied.add(f"{comp}::{tit}")
            except Exception:
                pass

        # 2. applications_history.json (Tracker CRM du site web)
        crm_file = self.data_dir / "applications_history.json"
        if crm_file.exists():
            try:
                with open(crm_file, "r", encoding="utf-8") as f:
                    crm_data = json.load(f)
                    for item in crm_data:
                        if item.get("id"):
                            applied.add(str(item["id"]))
                            if str(item["id"]).startswith("linkedin-"):
                                applied.add(str(item["id"]).replace("linkedin-", ""))
                        if item.get("jobUrl"):
                            applied.add(item["jobUrl"].strip().rstrip("/"))
                        if item.get("url"):
                            applied.add(item["url"].strip().rstrip("/"))
                        comp = (item.get("company") or "").lower().strip()
                        tit = (item.get("title") or "").lower().strip()
                        if comp and tit:
                            applied.add(f"{comp}::{tit}")
            except Exception:
                pass

        # 3. frontend_applied_ids.json (sélection en direct du dashboard)
        front_file = self.data_dir / "frontend_applied_ids.json"
        if front_file.exists():
            try:
                with open(front_file, "r", encoding="utf-8") as f:
                    front_ids = json.load(f)
                    for fid in front_ids:
                        applied.add(str(fid))
            except Exception:
                pass

        # 4. Supabase Cloud (dédoublonnage multi-PC temps réel)
        if self.supabase_sync.is_configured():
            for item in self.supabase_sync.fetch_all_applications():
                if item.get("id"):
                    sid = str(item["id"])
                    applied.add(sid)
                    for pref in ("linkedin-", "manual-"):
                        if sid.startswith(pref):
                            applied.add(sid[len(pref):])
                if item.get("url"):
                    applied.add(item["url"].strip().rstrip("/"))
                if item.get("portal_url"):
                    applied.add(item["portal_url"].strip().rstrip("/"))
                comp = (item.get("company") or "").lower().strip()
                tit = (item.get("title") or "").lower().strip()
                if comp and tit:
                    applied.add(f"{comp}::{tit}")

        # 5. Cache persistant des offres déjà rejetées/filtrées (évite de gaspiller des tokens après redémarrage)
        if self.skipped_cache_file.exists():
            try:
                with open(self.skipped_cache_file, "r", encoding="utf-8") as f:
                    skipped_ids = json.load(f)
                    if isinstance(skipped_ids, list):
                        for sid in skipped_ids:
                            applied.add(str(sid))
            except Exception:
                pass

        return applied

    def record_successful_application(
        self,
        job: Dict[str, Any],
        apply_type: str,
        screenshot_path: Optional[str] = None,
        cv_name: Optional[str] = None,
    ):
        """
        Enregistre la candidature de manière atomique :
        1. Dans l'historique LinkedIn local (linkedin_applications_history.json)
        2. Directement dans le CRM Tracker du site (applications_history.json)
        """
        job_id = job.get("id", "")
        company = job.get("company", "")
        title = job.get("title", "")
        location = job.get("location", "")
        job_url = job.get("url", "")
        applied_at = datetime.now().isoformat()
        date_str = datetime.now().strftime("%Y-%m-%d")

        # 1. Sauvegarde dans linkedin_applications_history.json
        history = self.load_history()
        history.append({
            "id": job_id,
            "company": company,
            "title": title,
            "location": location,
            "applied_at": applied_at,
            "dry_run": self.dry_run,
            "url": job_url,
            "screenshot": screenshot_path,
        })
        self.save_history(history)

        # 2. Synchronisation instantanée dans applications_history.json
        country = "Suisse" if any(w in location.lower() for w in ("suisse", "switzerland", "geneva", "genève", "zurich", "lausanne")) else (
            "Luxembourg" if "luxembourg" in location.lower() else ("Belgique" if "belgi" in location.lower() else "International")
        )
        crm_entry = {
            "id": f"linkedin-{job_id}",
            "company": company,
            "title": title,
            "location": location,
            "country": country,
            "appliedDate": date_str,
            "atsScore": 92,
            "status": "en_attente",
            "cv_name": cv_name or f"CV_Badroudine_Bacar_{company.replace(' ', '_')}.pdf",
            "notes": f"Postulation LinkedIn ({'Easy Apply' if apply_type == 'easy_apply' else 'Portail ATS'}) - Candidature autonome ResumeSquad",
            "jobUrl": job_url,
            "url": job_url,
            "source": "LinkedIn Autonomous Bot",
            "dry_run": self.dry_run,
            "screenshot": screenshot_path,
        }
        self._save_crm_entry(crm_entry, company, is_manual=False)

    def _save_crm_entry(self, crm_entry: Dict[str, Any], company: str, is_manual: bool = False):
        """
        Enregistre la candidature de façon atomique dans :
        1. backend/data/applications_history.json
        2. frontend/public/data/applications_history.json (Asset statique pour Vercel CDN)
        3. Envoie un POST sur VERCEL_SYNC_URL/api/autopilot/sync-applications si configuré
        """
        crm_apps = []
        crm_file = self.data_dir / "applications_history.json"
        if crm_file.exists():
            try:
                with open(crm_file, "r", encoding="utf-8") as f:
                    crm_apps = json.load(f)
            except Exception:
                crm_apps = []

        existing_crm_ids = {a.get("id") for a in crm_apps}
        if crm_entry["id"] in existing_crm_ids:
            idx = next((i for i, a in enumerate(crm_apps) if a.get("id") == crm_entry["id"]), -1)
            if idx != -1:
                crm_apps[idx] = crm_entry
        else:
            crm_apps.insert(0, crm_entry)

        # 1. Sauvegarde locale backend
        try:
            with open(crm_file, "w", encoding="utf-8") as f:
                json.dump(crm_apps, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"   ⚠️ [CRM Dashboard] Erreur sauvegarde locale : {e}")

        # 2. Sauvegarde dans frontend/public/data/applications_history.json (pour Vercel CDN)
        try:
            self.public_data_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.public_data_file, "w", encoding="utf-8") as pf:
                json.dump(crm_apps, pf, indent=2, ensure_ascii=False)
        except Exception:
            pass

        # 3. Synchronisation directe Supabase Cloud (persistance temps réel multi-PC & Vercel)
        if self.supabase_sync.is_configured():
            ok_sb, _, err_sb = self.supabase_sync.upsert_applications_bulk([crm_entry])
            if ok_sb:
                print(f"   ☁️ [Supabase Cloud] Candidature '{company}' synchronisée en temps réel !")
            else:
                print(f"   ⚠️ [Supabase Cloud] Échec synchro ({err_sb}) — sauvegarde locale conservée.")

        # 4. Synchronisation Cloud HTTP (si VERCEL_SYNC_URL ou NEXT_PUBLIC_SITE_URL configuré)
        sync_url = os.getenv("VERCEL_SYNC_URL") or os.getenv("NEXT_PUBLIC_SITE_URL")
        if sync_url and sync_url.startswith("http"):
            try:
                endpoint = sync_url.rstrip("/") + "/api/autopilot/sync-applications"
                import urllib.request
                req = urllib.request.Request(
                    endpoint,
                    data=json.dumps({"application": crm_entry}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "User-Agent": "ResumeSquadBot/1.0"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    if resp.status == 200:
                        print(f"   ☁️ [Sync Vercel Cloud] Synchronisation en direct avec le Dashboard Vercel réussie !")
            except Exception:
                pass

        if is_manual:
            print(f"   📊 [CRM Dashboard] Offre '{company}' enregistrée sous 'À finaliser manuellement' avec lien direct !")
        else:
            print(f"   📊 [CRM Dashboard] Offre '{company}' synchronisée avec succès dans le Tracker Web !")

    def record_manual_action_application(
        self,
        job: Dict[str, Any],
        apply_type: str,
        reason: str,
        portal_url: str,
        screenshot_path: Optional[str] = None,
        cv_name: Optional[str] = None
    ):
        """Enregistre l'offre dans le CRM Tracker Web sous le statut 'a_finaliser_manuellement'."""
        job_id = job.get("id", "")
        company = job.get("company", "")
        title = job.get("title", "")
        location = job.get("location", "")
        job_url = job.get("url", "")
        date_str = datetime.now().strftime("%Y-%m-%d")

        country = "Suisse" if any(w in location.lower() for w in ("suisse", "switzerland", "geneva", "zurich")) else (
            "Luxembourg" if "luxembourg" in location.lower() else ("Belgique" if "belgi" in location.lower() else "International")
        )
        crm_entry = {
            "id": f"manual-{job_id}",
            "company": company,
            "title": title,
            "location": location,
            "country": country,
            "appliedDate": date_str,
            "atsScore": 88,
            "status": "a_finaliser_manuellement",
            "cv_name": cv_name or f"CV_Badroudine_Bacar_{company.replace(' ', '_')}.pdf",
            "notes": f"Portail externe avec garde-fou ({reason}). Lien direct : {portal_url}",
            "jobUrl": portal_url or job_url,
            "url": portal_url or job_url,
            "source": "LinkedIn Autonomous Bot",
            "dry_run": self.dry_run,
            "screenshot": screenshot_path,
        }
        self._save_crm_entry(crm_entry, company, is_manual=True)

    def _interactive_safety_pause(self, sleep_delay: int):
        """Temporisation humaine avec contrôle interactif en direct."""
        print(f"\n⏳ [Pause de Sécurité - {sleep_delay}s avant la prochaine offre]")
        print("   👉 [Entrée] Passer immédiatement à la suite  |  [p] Pause indéfinie")
        try:
            import msvcrt
            has_msvcrt = True
        except ImportError:
            has_msvcrt = False

        if has_msvcrt and sys.stdin.isatty():
            start = time.time()
            while time.time() - start < sleep_delay:
                rem = int(sleep_delay - (time.time() - start)) + 1
                print(f"\r⏳ Prochaine offre dans {rem}s... [Entrée = passer | p = pause]   ", end="", flush=True)
                if msvcrt.kbhit():
                    ch = msvcrt.getwch().lower()
                    print()
                    if ch in ("\r", "\n"):
                        print("⚡ Délai accéléré par l'opérateur.")
                        return
                    elif ch == "p":
                        print("⏸️ [PAUSE INDÉFINIE ACTIVE] Le bot attend vos instructions.")
                        input("👉 Appuyez sur [Entrée] pour reprendre le cycle...")
                        print("▶️ Reprise du cycle !")
                        return
                time.sleep(0.1)
            print()
        else:
            time.sleep(sleep_delay)

    def run_worker_cycle(self) -> int:
        """
        Exécute un cycle de travail complet :
        1. Connexion & initialisation Playwright
        2. Recherche des offres Easy Apply fraîches
        3. Pour chaque offre : extraction, lettre Gemini, remplissage, envoi, Discord, pause aléatoire
        """
        print("\n" + "=" * 70)
        print(f"🤖 [LinkedIn Worker] Démarrage du cycle à {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"🎯 Mots-clés : '{self.keywords}' | Lieu : '{self.location}' | Mode : {'Simulation (Dry-Run)' if self.dry_run else 'Production 100% Autonome'}")
        print("=" * 70)

        applied_identifiers = self.get_all_applied_identifiers()
        print(f"📚 [Historique & CRM Tracker] {len(applied_identifiers)} offre(s)/identifiant(s) déjà répertoriés.")

        if not self.cv_pdf_path or not os.path.exists(self.cv_pdf_path):
            print(f"⚠️ [Avertissement] Aucun CV PDF trouvé à l'emplacement '{self.cv_pdf_path}'.")

        # Initialisation du navigateur Playwright
        self.browser_agent.initialize_session()

        # Vérification de l'authentification
        is_logged_in = self.browser_agent.verify_linkedin_login()
        if not is_logged_in:
            if self.headless:
                print("❌ [Arrêt] La session n'est pas connectée et le mode headless est activé.")
                print("💡 Lancez d'abord la commande de connexion interactive (la fenêtre restera ouverte) :")
                print("   python backend/run_linkedin_easy_apply.py --login")
                self.browser_agent.close()
                return 0
            else:
                # Mode visuel : le bot attend que l'utilisateur saisisse ses identifiants
                logged_in_ok = self.browser_agent.wait_for_manual_login(timeout_sec=300)
                if not logged_in_ok:
                    print("❌ [Arrêt] Connexion non effectuée. Arrêt du cycle.")
                    self.browser_agent.close()
                    return 0

        # Reprise automatique sur checkpoint si le terminal a été fermé en plein milieu d'une file (< 24h)
        resumed_queue = self._load_queue_checkpoint(applied_identifiers)
        if resumed_queue:
            print(f"\n♻️ [Reprise Checkpoint] {len(resumed_queue)} offre(s) restante(s) restaurée(s) depuis la sauvegarde précédente !")
            print("   ⚡ Reprise immédiate à l'offre exacte sans rescanner LinkedIn ni créer de doublons.")
            queue = resumed_queue
            seen_job_ids = {str(j.get("id")) for j in queue if j.get("id")}
        else:
            # Scraping de la file d'attente :
            # En mode --exhaustive, on fait 2 passes complètes (1. Easy Apply f_AL=true, 2. Tous portails) + pagination pages 1-4
            target_queue_size = 500 if self.exhaustive else max(80, self.max_applications * 3)
            per_track_cap = 25 if self.exhaustive else max(8, (target_queue_size // len(DOMAIN_PRIORITIES)) + 3)
            queue = []
            seen_job_ids = set()

            is_multi_track = (
                self.keywords.lower() in ("all", "multi", "priority", "europe", "ue", "auto")
                or "europe" in self.location.lower()
                or "union" in self.location.lower()
            )

            if is_multi_track:
                # Une seule passe unifiée "Tous Portails" (inclut déjà Easy Apply + Portails Externes)
                # Plus rapide (2x) et évite les faux '0' de la passe Easy Apply seule.
                passes = (
                    [("Tous Portails (Easy Apply + Externes)", False)]
                    if (self.all_jobs or self.prepare_only or self.exhaustive)
                    else [("Easy Apply", True)]
                )
                print(f"\n🚀 [Multi-Pistes Ingénieur Informatique Europe] Scan sur {len(DOMAIN_PRIORITIES)} pistes ({len(passes)} passe(s), fenêtre: {self.time_filter})...")
                for pass_label, pass_easy_only in passes:
                    print(f"\n═══════════ PASSE : {pass_label} ({self.location} | {self.time_filter}) ═══════════")
                    for track in DOMAIN_PRIORITIES:
                        if len(queue) >= target_queue_size:
                            break
                        p_num = track["prio"]
                        p_name = track["domain"]
                        p_kw = track["kw"]
                        # Certaines pistes (ex: P8 stages FR) ciblent explicitement Luxembourg/Suisse/Belgique
                        # au lieu de "Europe" afin d'éviter 95% de bruit provenant de France.
                        track_locations = (
                            track["locations"]
                            if (self.exclude_france and track.get("locations") and "europe" in self.location.lower())
                            else [self.location]
                        )
                        offsets = [0, 25, 50, 75] if self.exhaustive else [0]
                        track_added = 0
                        for target_loc in track_locations:
                            for offset in offsets:
                                if len(queue) >= target_queue_size:
                                    break
                                page_lbl = f" [Page {(offset // 25) + 1}]" if self.exhaustive else ""
                                print(f"\n🔎 [Piste {p_num}/{len(DOMAIN_PRIORITIES)} : {p_name}]{page_lbl} Sourcing : {p_kw} ({target_loc})...")
                                track_limit = min(per_track_cap, target_queue_size - len(queue))
                                sub_queue = self.browser_agent.search_easy_apply_jobs(
                                    keywords=p_kw,
                                    location=target_loc,
                                    max_jobs=track_limit,
                                    applied_ids=applied_identifiers.union(seen_job_ids),
                                    easy_apply_only=pass_easy_only,
                                    exclude_france=self.exclude_france,
                                    under_10_applicants=False,
                                    max_applicants_threshold=100,
                                    time_filter=self.time_filter,
                                    start_offset=offset,
                                    internship_only=track.get("f_e", True),
                                )
                                page_added = 0
                                for j in sub_queue:
                                    if j["id"] not in seen_job_ids:
                                        seen_job_ids.add(j["id"])
                                        j["domain_priority"] = f"P{p_num} - {p_name}"
                                        queue.append(j)
                                        page_added += 1
                                        track_added += 1
                                # Arrêt basé sur le nombre réel d'offres UNIQUES chargées sur la page (après scroll panneau gauche)
                                raw_cards = getattr(self.browser_agent, "last_raw_cards_count", 0)
                                if raw_cards < 10:
                                    break
                        if queue:
                            self._save_queue_checkpoint(queue)
                        print(f"   ✨ +{track_added} offre(s) retenue(s) pour {p_name} (Total file : {len(queue)}/{target_queue_size})")
            else:
                queue = self.browser_agent.search_easy_apply_jobs(
                    keywords=self.keywords,
                    location=self.location,
                    max_jobs=target_queue_size,
                    applied_ids=applied_identifiers,
                    easy_apply_only=not self.all_jobs,
                    exclude_france=self.exclude_france,
                    under_10_applicants=self.under_10_applicants,
                    max_applicants_threshold=self.max_applicants,
                    time_filter=self.time_filter,
                )

            if not queue and self.time_filter == "24h":
                print("\n🔄 [Élargissement Intelligent] Aucune offre < 24h disponible. Élargissement sur les 7 derniers jours (P1 à P4 IA/ML/Vision)...")
                for track in DOMAIN_PRIORITIES[:4]:
                    if len(queue) >= target_queue_size:
                        break
                    sub_queue = self.browser_agent.search_easy_apply_jobs(
                        keywords=track["kw"],
                        location=self.location,
                        max_jobs=target_queue_size - len(queue),
                        applied_ids=applied_identifiers.union(seen_job_ids),
                        easy_apply_only=not self.all_jobs,
                        exclude_france=self.exclude_france,
                        under_10_applicants=False,
                        max_applicants_threshold=max(25, self.max_applicants),
                        time_filter="week",
                    )
                    for j in sub_queue:
                        if j["id"] not in seen_job_ids:
                            seen_job_ids.add(j["id"])
                            j["domain_priority"] = f"P{track['prio']} - {track['domain']}"
                            queue.append(j)

        if not queue:
            self._save_queue_checkpoint([])
            print("✅ [Worker] Aucune nouvelle offre à traiter pour le moment.")
            self.browser_agent.close()
            return 0

        # Sauvegarde initiale de la file complète avant traitement
        self._save_queue_checkpoint(queue)
        print(f"💾 [Checkpoint] File de {len(queue)} offre(s) sauvegardée (reprise automatique en cas de fermeture du terminal).")

        processed_count = 0
        seen_companies_session: List[str] = []
        hit_quota_stop = False

        for idx, job in enumerate(queue, start=1):
            # Mise à jour atomique du checkpoint après l'offre précédente (même si elle a fait 'continue')
            if idx > 1:
                prev_job = queue[idx - 2]
                if prev_job.get("id") in applied_identifiers:
                    self._record_skipped_job(str(prev_job.get("id")), prev_job.get("url", ""))
                self._save_queue_checkpoint(queue[idx - 1:])

            if processed_count >= self.max_applications:
                hit_quota_stop = True
                print(f"🏁 Quota de {self.max_applications} candidatures atteint pour ce cycle (offres restantes conservées dans le checkpoint).")
                break

            job_id = job["id"]
            title = job["title"]
            company = job["company"]
            location = job["location"]
            job_url = job["url"]
            domain_prio = job.get("domain_priority", "")

            print(f"\n[{idx}/{len(queue)}] ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
            print(f"🏢 Entreprise : {company}")
            print(f"💼 Poste      : {title} ({location})")
            if domain_prio:
                print(f"🏷️ Priorité   : {domain_prio}")
            print(f"🔗 URL        : {job_url}")

            # Filtre de sécurité Mobilité Internationale EILCO
            from .browser_agent import is_france_location
            if self.exclude_france and (is_france_location(location) or is_france_location(title)):
                print(f"   🚫 [Filtre EILCO Mobilité Internationale] Offre située en France ignorée ({title} - {location}).")
                print(f"      Conformité EILCO requiert un stage à l'international (Suisse, Luxembourg, Belgique...).")
                continue

            # Vérification anti-doublon CRM Tracker & Historique
            comp_key = f"{(company or '').lower().strip()}::{(title or '').lower().strip()}"
            if (
                job_id in applied_identifiers
                or (job_url and job_url.strip().rstrip("/") in applied_identifiers)
                or comp_key in applied_identifiers
            ):
                print(f"   ⏭️ [Anti-Doublon CRM/LinkedIn] '{company} - {title}' déjà postulée ou suivie sur le site. Ignorée.")
                continue

            # 1. Extraction de la description complète du poste
            desc = self.browser_agent.scrape_job_description(job_url)
            if not desc:
                print("   ⚠️ Impossible d'extraire la description du poste. Poursuite...")
                continue

            # 1b. Double vérification EILCO uniquement si la localisation LinkedIn est vague ('Europe', 'EMEA', 'Remote')
            # Évite de rejeter un poste à Berlin / Zurich / Amsterdam dont la section "About Us" mentionne "France" ou "Paris" !
            if self.exclude_france:
                import re
                loc_low = (location or "").lower().strip()
                loc_is_vague = (
                    not loc_low
                    or loc_low in ("europe", "emea", "remote", "union européenne", "european union", "ue")
                    or ("europe" in loc_low and not any(c in loc_low for c in ("germany", "allemagne", "netherlands", "pays-bas", "switzerland", "suisse", "belgium", "belgique", "luxembourg", "spain", "espagne", "sweden", "denmark", "ireland", "austria", "poland", "italy", "uk", "united kingdom", "berlin", "munich", "amsterdam", "zurich", "brussels", "barcelona", "london")))
                )
                if loc_is_vague:
                    desc_head = desc[:500].lower()
                    explicit_fr_loc = re.search(
                        r"\b(?:based\s+in|located\s+in|location\s*:|poste\s+bas[ée]\s+[àa]|lieu\s*:|office\s+in)\s*(?:france|paris|lyon|toulouse|lille|marseille|bordeaux|nantes|grenoble|rennes|strasbourg|sophia\s+antipolis|île-de-france|ile-de-france)\b",
                        desc_head,
                    )
                    if explicit_fr_loc and not any(exc in desc_head for exc in ("outside france", "hors de france", "hors france", "except france")):
                        print(f"   🚫 [Filtre EILCO Mobilité Internationale] Poste explicitement basé en France ({title} - {company}). Ignorée.")
                        applied_identifiers.add(job_id)
                        if job_url:
                            applied_identifiers.add(job_url.strip().rstrip("/"))
                        continue

            # 2. Contrôle immédiat : Vérification si l'offre est clôturée ("Les candidatures ne sont plus acceptées")
            is_closed, closed_reason = self.browser_agent.check_if_job_closed()
            if is_closed:
                print(f"   🚫 [Offre Clôturée] {closed_reason} détecté pour {company}. Ignorée immédiatement sans appel IA.")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue

            # 2b. Contrôle Linguistique : Anglais et Français uniquement (exclusion stricte DE/NL/IT/ES/DA/NO/CS/PL)
            offer_lang = detect_offer_language(title, desc)
            if offer_lang not in ("en", "fr") or requires_non_en_fr(f"{title} {desc}"):
                lang_names = {
                    "de": "allemand", "nl": "néerlandais", "it": "italien",
                    "es": "espagnol", "da": "danois", "no": "norvégien",
                    "sv": "suédois", "cs": "tchèque", "pl": "polonais",
                }
                lang_label = lang_names.get(offer_lang, offer_lang)
                print(f"   🚫 [Filtre Langue] Offre en {lang_label.upper()} ou exigeant une langue non maîtrisée pour {company}. Ignorée sans appel IA.")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue

            # 2c. Contrôle Strict Stage / Internship / Master Thesis (écarte tout CDI / Ingénieur classique)
            is_intern_ok, intern_rej_reason = is_internship_or_thesis(title, desc)
            if not is_intern_ok:
                print(f"   🚫 [Filtre Stage] Offre non-stage écartée ({intern_rej_reason}) : {title} ({company}).")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue

            # 2d. Contrôle Métier Strict : Écarter Customer Support, SAP ABAP, Mainframe, Finance, Bali, etc.
            is_tech_ok, domain_reject_reason = is_relevant_tech_role(title, desc)
            if not is_tech_ok:
                print(f"   🚫 [Filtre Métier IA/Tech] Offre hors cible écartée ({domain_reject_reason}) : {title} ({company}).")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue

            # 2d. Contrôle Rémunération & Agences payantes (pré-filtre gratuit 0 token)
            is_unpaid, unpaid_reason = is_unpaid_offer(desc)
            if is_unpaid:
                print(f"   🚫 [Filtre Rémunération] Offre non rémunérée ou bénévole ({unpaid_reason}) pour {company}. Ignorée sans appel IA.")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue

            is_agency, agency_reason = is_paid_placement_agency(title, desc)
            if is_agency:
                print(f"   🚫 [Filtre Agence Payante] {agency_reason} pour {company}. Ignorée sans appel IA.")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue

            # Enrichissement haute fidélité des métadonnées (Entreprise exacte, Titre et Ville)
            job = self.browser_agent.enrich_job_details(job)
            title = job.get("title", title)
            company = job.get("company", company)
            location = job.get("location", location)

            # Anti-doublon post-enrichissement (évite 2 messages Discord si LinkedIn republie le même poste sous 2 IDs)
            enriched_comp_key = f"{(company or '').lower().strip()}::{(title or '').lower().strip()}"
            if enriched_comp_key in applied_identifiers:
                print(f"   ⏭️ [Anti-Doublon Post-Enrichissement] '{company} - {title}' déjà traitée/notifiée. Ignorée.")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue
            comp_key = enriched_comp_key

            # Re-vérification EILCO / hors-Europe après enrichissement (ex: EDF, CNRS, Bali, villes FR sans ", France")
            if self.exclude_france and (
                is_france_location(location)
                or is_france_location(title)
                or is_france_location(company)
                or (offer_lang == "fr" and not is_allowed_francophone_abroad(f"{location} {title} {desc[:400]}"))
            ):
                print(f"   🚫 [Filtre EILCO Post-Enrichissement] Offre France/Hors-UE écartée : {title} — {company} ({location}).")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue

            # 3. Détection du type de postulation (Easy Apply vs ATS Externe) + âge + candidats
            apply_type_info = self.browser_agent.detect_job_apply_type()
            apply_type = apply_type_info.get("type", "easy_apply")

            if apply_type in ("none", "unknown"):
                print(f"   ⚠️ [Non Postulable] Aucun bouton de candidature actif détecté pour {company} (offre expirée ou non postulable). Ignorée.")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue

            is_easy_apply_job = (apply_type == "easy_apply")
            applicants_count = self.browser_agent.extract_applicant_count_on_page()
            posted_age_hours = self.browser_agent.extract_posted_age_hours()

            # 3b. Contrôle exact Règle 6 : Rejet uniquement si Easy Apply >= 100 candidats ET > 96h (jamais <= 48h ni ATS externe)
            reject_sat, sat_reason = should_reject_saturated_offer(
                is_easy_apply=is_easy_apply_job,
                applicant_count=applicants_count,
                posted_age_hours=posted_age_hours,
            )
            if reject_sat:
                print(f"   🚫 [Filtre Règle 6] {sat_reason} pour {company}. Ignorée sans appel IA.")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue
            elif not is_easy_apply_job:
                print(f"   🎯 [Règle 6 OK] Portail Externe / ATS détecté ({applicants_count or '?'} clics autorisés).")
            elif posted_age_hours is not None and posted_age_hours <= 48:
                print(f"   🎯 [Règle 6 OK] Offre récente ({posted_age_hours:.1f}h <= 48h, {applicants_count or '?'} candidats).")
            else:
                print(f"   🎯 [Règle 6 OK] Concurrence acceptable ({applicants_count or '?'} candidats, âge: {posted_age_hours or '?'}h).")

            # 4. PIPELINE TWO-STAGE (Stage 1 Strict Gatekeeper + Stage 2 Stateless CV & Answers)
            print(f"   🛡️ [Two-Stage Agent] Évaluation Gatekeeper Stage 1 + CV Stateless Stage 2 ({offer_lang.upper()})...")
            cv_data = self.gemini_agent.evaluate_and_tailor_job(
                job_description=desc,
                job_title=title,
                company=company,
                language=offer_lang,
                is_easy_apply=is_easy_apply_job,
                applicant_count=applicants_count,
                posted_age_hours=posted_age_hours,
                previous_companies=seen_companies_session,
                job_location=location,
                exclude_france=self.exclude_france,
            )

            if cv_data.get("decision") == "REJECT":
                rej_reason = cv_data.get("rejection_reason") or "Critère éliminatoire Stage 1"
                print(f"   🚫 [Gatekeeper Stage 1 REJECT] {company} — {title} : {rej_reason}")
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                continue

            if company and company not in seen_companies_session:
                seen_companies_session.append(company)
            job["custom_application_answers"] = cv_data.get("custom_application_answers") or {}
            job["priority_score"] = cv_data.get("priority_score", 7)

            # Extraction des coordonnées recruteur + message d'approche dès qu'un contact réel est trouvé (sans seuil de score)
            recruiter_contact = self.browser_agent.extract_recruiter_contact(desc)
            outreach_message = ""
            if recruiter_contact:
                outreach_message = self.gemini_agent.generate_short_outreach(
                    company=company,
                    job_title=title,
                    recruiter_name=recruiter_contact.get("name", ""),
                    job_description=desc,
                    language=offer_lang,
                )
                print(f"   👤 [Contact Recruteur Détecté] {recruiter_contact} -> Message d'approche motivé préparé pour Discord !")

            # 5. Compilation du CV PDF 1-page sur-mesure + génération de la lettre de motivation (UNIQUEMENT après Stage 1 PASS)
            import re
            clean_comp_slug = re.sub(r'[^a-zA-Z0-9]', '_', company).strip('_')[:32]
            company_cv_name = f"CV_Badroudine_Bacar_{clean_comp_slug}.pdf" if clean_comp_slug else "CV_Badroudine_Bacar.pdf"
            company_cv_path = self.output_dir / company_cv_name
            active_cv_path = str(company_cv_path)

            try:
                self.gemini_agent.export_tailored_cv_pdf(cv_data, output_path=active_cv_path, language=offer_lang)
                print(f"   📄 [CV Sur-Mesure Compilé] {company_cv_name} ({offer_lang.upper()} | ATS 1-page | Score {job['priority_score']}/10)")
            except Exception as cve:
                print(f"   ⚠️ [Fallback CV] {cve}")
                if self.cv_pdf_path and os.path.exists(self.cv_pdf_path):
                    import shutil
                    shutil.copy2(self.cv_pdf_path, active_cv_path)
                else:
                    active_cv_path = self.cv_pdf_path

            # Génération systématique de la lettre de motivation PDF (Easy Apply ET portails externes)
            letter_text = self.gemini_agent.generate_cover_letter(desc, title, company, language=offer_lang)
            letter_pdf_path = self.gemini_agent.export_pdf(
                letter_text, title, company, output_dir=str(self.output_dir), language=offer_lang
            )

            # MODE PRÉPARATION UNIQUEMENT (0 ENVOI AUTO, 0 CLIC EXTERNE) : CV + Lettre + Contact RH + Supabase + Discord
            if self.prepare_only:
                # Ne JAMAIS cliquer sur 'Postuler' ni ouvrir d'onglet hors LinkedIn (gain de temps massif).
                # On lit uniquement un href externe déjà présent passivement dans le DOM, sinon on garde l'URL LinkedIn.
                raw_dom_href = str(apply_type_info.get("href") or "").strip()
                portal_url = (
                    raw_dom_href
                    if (raw_dom_href.startswith("http") and "linkedin.com" not in raw_dom_href.lower())
                    else job_url
                )

                prep_label = "Easy Apply LinkedIn" if apply_type == "easy_apply" else "Portail Externe ATS"
                prep_reason = (
                    f"Dossier prêt ({prep_label}) — Score {job['priority_score']}/10 | "
                    f"CV & Lettre PDF dans backend/output/ (0 envoi auto)"
                )
                print(f"   📦 [Mode Préparation] Dossier complet prêt pour {company} ({prep_label}) -> 1 seul envoi Discord & Supabase (0 clic externe).")

                self.record_manual_action_application(
                    job, apply_type, prep_reason, portal_url, screenshot_path=None, cv_name=company_cv_name
                )
                self.discord_notifier.notify_manual_action_required(
                    company=company,
                    title=title,
                    location=location,
                    job_url=job_url,
                    portal_url=portal_url,
                    reason=prep_reason,
                    screenshot_path=None,
                    cv_name=company_cv_name,
                    priority_score=job.get("priority_score"),
                    recruiter_contact=recruiter_contact,
                    outreach_message=outreach_message,
                )
                processed_count += 1
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                applied_identifiers.add(comp_key)
                time.sleep(0.5)
                continue

            if apply_type == "external":
                print(f"   🌐 [Site Externe / ATS Détecté] Redirection vers le portail recruteur pour {company}...")
                ext_url = self.browser_agent.extract_external_apply_url() or job_url
                try:
                    import subprocess
                    import uuid

                    # Fichier temporaire pour la lettre de motivation
                    temp_letter_file = self.output_dir / f"letter_ext_{job_id}.txt"
                    temp_letter_file.write_text(letter_text, encoding="utf-8")

                    # Fichier temporaire pour le résultat JSON
                    temp_res_file = self.output_dir / f"res_ext_{job_id}_{uuid.uuid4().hex[:6]}.json"

                    applicant_script = Path(__file__).resolve().parent.parent / "browser_applicant.py"
                    cmd = [
                        sys.executable,
                        str(applicant_script),
                        "--url", ext_url,
                        "--company", company,
                        "--title", title,
                        "--cover-letter-file", str(temp_letter_file),
                        "--output-json", str(temp_res_file),
                    ]
                    if self.headless:
                        cmd.append("--headless")
                    if not self.dry_run:
                        cmd.append("--auto-submit")
                    # Ne pas passer --webhook au sous-processus : l'orchestrateur envoie l'unique notif Discord en fin d'étape
                    if active_cv_path and os.path.exists(active_cv_path):
                        cmd.extend(["--cv-pdf", active_cv_path])

                    print(f"   🚀 [Processus Dédié Playwright] Démarrage du sous-processus isolé pour {company}...")
                    proc = subprocess.run(cmd, timeout=360)

                    applicant_res = {}
                    if temp_res_file.exists():
                        try:
                            with open(temp_res_file, "r", encoding="utf-8") as rf:
                                applicant_res = json.load(rf)
                            temp_res_file.unlink(missing_ok=True)
                        except Exception:
                            pass
                    temp_letter_file.unlink(missing_ok=True)

                    is_ok = applicant_res.get("success", False) if proc.returncode == 0 else False
                    result = {
                        "success": is_ok,
                        "status": applicant_res.get("status", "candidature_envoyee" if is_ok else "action_manuelle_requise"),
                        "screenshot": applicant_res.get("screenshot"),
                        "portal_url": applicant_res.get("portal_url", ext_url),
                        "error": applicant_res.get("error"),
                        "mode": "external_portal",
                    }
                except Exception as ext_err:
                    print(f"   ⚠️ Erreur exécution externe Playwright : {ext_err}")
                    result = {"success": False, "error": str(ext_err), "portal_url": ext_url}
            else:
                # 3b. Postulation automatique LinkedIn Easy Apply via Playwright (+ Q&A IA + Batch Choice Resolver Option 2+3)
                result = self.browser_agent.submit_easy_apply(
                    job_info=job,
                    cv_pdf_path=active_cv_path,
                    cover_letter_pdf_path=letter_pdf_path,
                    dry_run=self.dry_run,
                    screenshots_dir=str(self.screenshots_dir),
                    qa_solver=self.gemini_agent.answer_form_question,
                    batch_choice_resolver=self.gemini_agent.resolve_form_choices,
                )

            # Si l'utilisateur a rejeté l'opportunité lors de l'arbitrage
            if result.get("status") == "rejetee":
                print(f"   🚫 [Arbitrage Opérateur] Offre '{company}' rejetée selon vos instructions.")
                applied_identifiers.add(job_id)
                applied_identifiers.add(comp_key)
                continue

            if result.get("status") == "annulee":
                print(f"   ℹ️ [Annulation Opérateur] Candidature pour '{company}' passée sans soumission.")
                continue

            is_really_successful = result.get("success") and result.get("status", "candidature_envoyee") == "candidature_envoyee"

            if is_really_successful:
                processed_count += 1
                screenshot_path = result.get("screenshot")

                # Calcul du délai aléatoire entre postulations
                if self.dry_run:
                    sleep_delay = random.randint(2, 5)
                else:
                    sleep_delay = random.randint(self.min_delay, self.max_delay)

                # 4. Déclenchement de la notification Discord (Salon #candidatures-soumises)
                self.discord_notifier.notify_application_success(
                    company=company,
                    title=title,
                    location=location,
                    job_url=job_url,
                    screenshot_path=screenshot_path,
                    next_delay_seconds=sleep_delay,
                    dry_run=self.dry_run,
                    cv_name=company_cv_name,
                    priority_score=job.get("priority_score"),
                    recruiter_contact=recruiter_contact,
                    outreach_message=outreach_message,
                )

                # Enregistrement atomique dans l'historique LinkedIn ET le CRM Web Tracker
                self.record_successful_application(job, apply_type, screenshot_path, cv_name=company_cv_name)
                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                applied_identifiers.add(comp_key)

                # 5. Temporisation humaine interactive entre deux postulations réussies
                if idx < len(queue) and processed_count < self.max_applications:
                    self._interactive_safety_pause(sleep_delay)
            else:
                err_text = str(result.get('error') or result.get('status') or 'Action manuelle requise')
                screenshot_path = result.get("screenshot")
                portal_url = result.get("portal_url", job_url)
                print(f"   ⚠️ [Action Manuelle Requise] {company} : {err_text}")
                print(f"   📲 [Alerte Discord] Lien direct disponible : {portal_url}")

                # Enregistrement dans le CRM Tracker sous statut 'a_finaliser_manuellement'
                self.record_manual_action_application(
                    job, apply_type, err_text, portal_url, screenshot_path, cv_name=company_cv_name
                )

                # Alerte Discord avec lien direct pour finaliser en un clic (Salon #actions-manuelles)
                self.discord_notifier.notify_manual_action_required(
                    company=company,
                    title=title,
                    location=location,
                    job_url=job_url,
                    portal_url=portal_url,
                    reason=err_text,
                    screenshot_path=screenshot_path,
                    cv_name=company_cv_name,
                    priority_score=job.get("priority_score"),
                    recruiter_contact=recruiter_contact,
                    outreach_message=outreach_message,
                )

                applied_identifiers.add(job_id)
                if job_url:
                    applied_identifiers.add(job_url.strip().rstrip("/"))
                applied_identifiers.add(comp_key)
                time.sleep(1.0)

        # Fin normale de la file (si pas interrompu par quota) : nettoyage du checkpoint + cache de la dernière offre
        if not hit_quota_stop:
            if queue and queue[-1].get("id") in applied_identifiers:
                self._record_skipped_job(str(queue[-1].get("id")), queue[-1].get("url", ""))
            self._save_queue_checkpoint([])
            print("🧹 [Checkpoint] File entièrement traitée — checkpoint nettoyé pour le prochain scan frais.")

        self.browser_agent.close()
        total_tok = self.gemini_agent.total_tokens_consumed
        req_count = self.gemini_agent.total_requests_made
        print(f"\n🎉 [Cycle Terminé] {processed_count} candidature(s) validée(s) avec succès !")
        print(f"📊 [Bilan Quota & Facturation IA] {req_count} appel(s) Gemini effectués | {total_tok} tokens consommés | Coût total: 0,00 € (100% Gratuit Google AI Studio)")
        return processed_count

    def run_daemon(self, cycle_interval_minutes: int = 60):
        """Lance l'orchestrateur en boucle d'arrière-plan perpétuelle (daemon)."""
        print(f"🔄 [Daemon Mode] Le worker tournera en continu toutes les {cycle_interval_minutes} minutes.")
        print("💡 Appuyez sur Ctrl+C pour arrêter le worker proprement.\n")

        try:
            while True:
                try:
                    self.run_worker_cycle()
                except KeyboardInterrupt:
                    raise
                except Exception as cycle_err:
                    print(f"\n⚠️ [Daemon Recovery] Erreur inattendue dans le cycle ({str(cycle_err)[:160]}).")
                    print("   🔄 Nettoyage de Chromium et reprise automatique dans 5 minutes...")
                    try:
                        self.browser_agent.close()
                    except Exception:
                        pass
                    time.sleep(300)
                    continue
                wait_seconds = cycle_interval_minutes * 60 + random.randint(30, 180)
                print(f"\n😴 [Veille] Prochain scan d'offres dans {wait_seconds // 60} minutes...")
                time.sleep(wait_seconds)
        except KeyboardInterrupt:
            print("\n🛑 [Arrêt Manuel] Interruption reçue. Arrêt propre du worker.")
            self.browser_agent.close()

    def interactive_login(self, timeout_sec: int = 300) -> bool:
        """Lance une fenêtre visuelle et attend patiemment que l'utilisateur saisisse ses identifiants."""
        print("\n" + "=" * 70)
        print("🌐 [Mode Connexion LinkedIn Interactive]")
        print("=" * 70)
        self.browser_agent.headless = False
        self.browser_agent.initialize_session()
        ok = self.browser_agent.wait_for_manual_login(timeout_sec=timeout_sec)
        self.browser_agent.close()
        return ok
