"""
ats_board_sourcing.py — Sourcing direct & Auto-Apply sur les boards publics Greenhouse et Lever.
Avantages :
- API JSON publiques officielles (zéro blocage anti-bot LinkedIn)
- Formulaires 1 page sans création de compte ni mot de passe (haute conversion Playwright)
- Passe par le même pipeline Two-Stage (Stage 1 Gatekeeper + Stage 2 CV Stateless) + Supabase + Discord
"""

import os
import re
import sys
import json
import uuid
import html
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple

from .browser_agent import (
    detect_offer_language,
    requires_non_en_fr,
    is_relevant_tech_role,
    is_unpaid_offer,
    is_paid_placement_agency,
    is_france_location,
)
from .gemini_agent import GeminiCoverLetterGenerator
from .discord_notifier import DiscordNotifier
from .supabase_sync import SupabaseSync


# Entreprises Tech / IA européennes (Suisse, Allemagne, Pays-Bas, Irlande, Belgique, Luxembourg, Remote EU)
GREENHOUSE_BOARDS: List[Tuple[str, str]] = [
    ("adyen", "Adyen"),
    ("celonis", "Celonis"),
    ("deepl", "DeepL"),
    ("helsing", "Helsing"),
    ("wayve", "Wayve"),
    ("synthesia", "Synthesia"),
    ("databricks", "Databricks"),
    ("stripe", "Stripe"),
    ("cloudflare", "Cloudflare"),
    ("datadog", "Datadog"),
    ("gitlab", "GitLab"),
    ("elastic", "Elastic"),
    ("sonarsource", "Sonar"),
    ("scandit", "Scandit"),
    ("anybotics", "ANYbotics"),
    ("nexthink", "Nexthink"),
    ("n26", "N26"),
    ("personio", "Personio"),
    ("getyourguide", "GetYourGuide"),
    ("flix", "Flix"),
    ("bolt", "Bolt"),
    ("wise", "Wise"),
    ("checkoutcom", "Checkout.com"),
    ("truelayer", "TrueLayer"),
    ("isomorphic", "Isomorphic Labs"),
    ("graphcore", "Graphcore"),
    ("alephalpha", "Aleph Alpha"),
    ("qdrant", "Qdrant"),
]

LEVER_BOARDS: List[Tuple[str, str]] = [
    ("mistral", "Mistral AI"),
    ("huggingface", "Hugging Face"),
    ("anyscale", "Anyscale"),
    ("palantir", "Palantir"),
    ("spotify", "Spotify"),
    ("klarna", "Klarna"),
    ("vinted", "Vinted"),
    ("alan", "Alan"),
    ("doctolib", "Doctolib"),
    ("payfit", "PayFit"),
    ("backmarket", "Back Market"),
    ("revolut", "Revolut"),
    ("deliveroo", "Deliveroo"),
    ("criteo", "Criteo"),
    ("contentful", "Contentful"),
]

EUROPE_LOCATION_SIGNALS = (
    "switzerland", "suisse", "zurich", "zürich", "geneva", "genève", "lausanne", "basel", "bern",
    "luxembourg", "belgium", "belgique", "brussels", "bruxelles", "antwerp", "ghent", "leuven",
    "germany", "allemagne", "munich", "münchen", "berlin", "hamburg", "cologne", "frankfurt", "stuttgart",
    "netherlands", "amsterdam", "rotterdam", "utrecht", "eindhoven", "delft",
    "ireland", "dublin", "cork",
    "united kingdom", "london", "cambridge", "oxford", "edinburgh", "uk",
    "sweden", "stockholm", "denmark", "copenhagen", "norway", "oslo", "finland", "helsinki",
    "spain", "madrid", "barcelona", "italy", "milan", "poland", "warsaw", "krakow",
    "austria", "vienna", "czech", "prague", "portugal", "lisbon", "estonia", "tallinn",
    "europe", "emea", "eu remote", "remote - europe", "remote (europe)",
)

NON_EU_EXCLUSIVE_SIGNALS = (
    "united states", "san francisco", "new york", "seattle", "austin", "boston", "california",
    "canada", "toronto", "vancouver", "india", "bangalore", "bengaluru", "singapore", "tokyo", "australia", "sydney",
)

INTERN_TITLE_SIGNALS = (
    "intern", "internship", "stage", "stagiaire", "master thesis", "msc thesis", "graduation", "pfe", "thesis",
)


def strip_html(raw_html: str) -> str:
    txt = html.unescape(raw_html or "")
    txt = re.sub(r"<[^>]+>", " ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def is_short_summer_internship(title: str = "", desc: str = "") -> bool:
    """Écarte instantanément (0 token) les stages d'été strictement courts (10-12 semaines), sans rejeter les plages flexibles (3-6 mois / min 3 mois)."""
    combined = f"{title} {desc[:2500]}".lower()
    if any(
        ok in combined
        for ok in (
            "6-month", "6 months", "5-6 months", "3-6 months", "3–6 months",
            "3 to 6 months", "4-6 months", "4–6 months", "min. 3 months",
            "min 3 months", "minimum 3 months", "6 mois", "5 to 6 months",
        )
    ):
        return False
    return bool(re.search(r"\b(?:10|11|12)[\s-]*week(?:s)?\b|\bsummer\s+(?:2027\s+)?intern(?:ship)?\b|\b3[\s-]*month(?:s)?\s+summer", combined))


def is_eligible_eu_intern_posting(title: str, location: str, exclude_france: bool = True) -> bool:
    """Vérifie rapidement qu'une offre Greenhouse/Lever est un stage/thèse situé en Europe (hors France si EILCO)."""
    t_low = (title or "").lower()
    loc_low = (location or "").lower()

    if not any(sig in t_low for sig in INTERN_TITLE_SIGNALS):
        return False

    if exclude_france and (is_france_location(location) or is_france_location(title)):
        return False

    has_eu = any(sig in loc_low for sig in EUROPE_LOCATION_SIGNALS)
    has_non_eu = any(sig in loc_low for sig in NON_EU_EXCLUSIVE_SIGNALS)
    if has_non_eu and not has_eu:
        return False
    return has_eu


def fetch_greenhouse_jobs(slug: str, company_name: str, exclude_france: bool = True) -> List[Dict[str, Any]]:
    """Interroge l'API publique Greenhouse d'une entreprise et retourne les offres de stage Europe."""
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    results: List[Dict[str, Any]] = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ResumeSquadATS/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            if resp.status != 200:
                return []
            payload = json.loads(resp.read().decode("utf-8"))
            for j in payload.get("jobs", []):
                title = str(j.get("title") or "").strip()
                location = str((j.get("location") or {}).get("name") or "").strip()
                if not is_eligible_eu_intern_posting(title, location, exclude_france=exclude_france):
                    continue
                desc = strip_html(j.get("content") or "")
                job_url = str(j.get("absolute_url") or "").strip()
                if not job_url:
                    continue
                results.append({
                    "id": f"gh-{slug}-{j.get('id')}",
                    "company": company_name,
                    "title": title,
                    "location": location,
                    "url": job_url,
                    "description": desc,
                    "ats_provider": "greenhouse",
                })
    except Exception:
        pass
    return results


def fetch_lever_jobs(slug: str, company_name: str, exclude_france: bool = True) -> List[Dict[str, Any]]:
    """Interroge l'API publique Lever d'une entreprise et retourne les offres de stage Europe."""
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    results: List[Dict[str, Any]] = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ResumeSquadATS/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            if resp.status != 200:
                return []
            jobs_list = json.loads(resp.read().decode("utf-8"))
            if not isinstance(jobs_list, list):
                return []
            for j in jobs_list:
                title = str(j.get("text") or "").strip()
                cats = j.get("categories") or {}
                location = str(cats.get("location") or "").strip()
                if not is_eligible_eu_intern_posting(title, location, exclude_france=exclude_france):
                    continue
                desc_parts = [
                    strip_html(j.get("description") or ""),
                    strip_html(j.get("additional") or ""),
                ]
                for lst in (j.get("lists") or []):
                    desc_parts.append(strip_html(lst.get("text") or ""))
                    desc_parts.append(strip_html(lst.get("content") or ""))
                desc = "\n".join(p for p in desc_parts if p)
                job_url = str(j.get("applyUrl") or j.get("hostedUrl") or "").strip()
                if not job_url:
                    continue
                results.append({
                    "id": f"lever-{slug}-{j.get('id')}",
                    "company": company_name,
                    "title": title,
                    "location": location,
                    "url": job_url,
                    "description": desc,
                    "ats_provider": "lever",
                })
    except Exception:
        pass
    return results


def run_ats_boards_cycle(
    max_applications: int = 10,
    headless: bool = False,
    dry_run: bool = False,
    exclude_france: bool = True,
    prepare_only: bool = False,
) -> int:
    """
    Cycle complet Greenhouse + Lever :
    1. Scan des API JSON publiques (zéro LinkedIn, zéro login)
    2. Dédoublonnage Supabase + pré-filtres gratuits + Gatekeeper Stage 1 + CV Stateless Stage 2
    3. Auto-fill & soumission 1-page via browser_applicant.py
    4. Synchro temps réel Supabase + alertes Discord (avec contact recruteur + message court si trouvé)
    """
    base_dir = Path(__file__).resolve().parent.parent.parent
    output_dir = base_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    applicant_script = base_dir / "app" / "browser_applicant.py"

    gemini = GeminiCoverLetterGenerator()
    discord = DiscordNotifier()
    sb = SupabaseSync()

    print("=" * 72)
    print(f"🚀 [ATS Direct Worker] Scan Greenhouse ({len(GREENHOUSE_BOARDS)}) + Lever ({len(LEVER_BOARDS)})")
    print("=" * 72)

    applied_ids = set()
    if sb.is_configured():
        for row in sb.fetch_all_applications():
            if row.get("id"):
                applied_ids.add(str(row["id"]))
            if row.get("url"):
                applied_ids.add(str(row["url"]).strip().rstrip("/"))
            comp = (row.get("company") or "").lower().strip()
            tit = (row.get("title") or "").lower().strip()
            if comp and tit:
                applied_ids.add(f"{comp}::{tit}")

    discovered: List[Dict[str, Any]] = []
    for slug, comp in GREENHOUSE_BOARDS:
        found = fetch_greenhouse_jobs(slug, comp, exclude_france=exclude_france)
        if found:
            print(f"   🌱 [Greenhouse] {comp} : {len(found)} stage(s)/thèse(s) Europe détecté(s)")
            discovered.extend(found)

    for slug, comp in LEVER_BOARDS:
        found = fetch_lever_jobs(slug, comp, exclude_france=exclude_france)
        if found:
            print(f"   ⚡ [Lever] {comp} : {len(found)} stage(s)/thèse(s) Europe détecté(s)")
            discovered.extend(found)

    print(f"\n📋 [ATS Direct] {len(discovered)} offre(s) brute(s) collectée(s) avant filtrage.")
    if not discovered:
        return 0

    processed = 0
    attempted = 0
    seen_companies: List[str] = []
    attempted_companies: Dict[str, int] = {}
    max_per_company = 3 if prepare_only else 1

    for job in discovered:
        if attempted >= max_applications:
            print(f"🏁 Plafond de {max_applications} offre(s) traitée(s) atteint pour ce cycle ATS.")
            break

        jid = job["id"]
        company = job["company"]
        title = job["title"]
        location = job["location"]
        url = job["url"]
        desc = job["description"]
        comp_low = company.lower().strip()
        comp_key = f"{comp_low}::{title.lower().strip()}"

        if attempted_companies.get(comp_low, 0) >= max_per_company:
            continue

        if jid in applied_ids or url.rstrip("/") in applied_ids or comp_key in applied_ids:
            continue

        # Pré-filtres 0 token (dont stages d'été 12 semaines)
        if is_short_summer_internship(title, desc):
            print(f"   🚫 [Filtre Durée 0-token] Stage d'été court écarté : {company} — {title}")
            continue
        lang = detect_offer_language(title, desc)
        if lang not in ("en", "fr") or requires_non_en_fr(f"{title} {desc}"):
            continue
        ok_tech, _ = is_relevant_tech_role(title, desc)
        if not ok_tech:
            continue
        if is_unpaid_offer(desc)[0] or is_paid_placement_agency(title, desc)[0]:
            continue

        print(f"\n🏢 [ATS {job['ats_provider'].upper()}] {company} — {title} ({location})")
        cv_data = gemini.evaluate_and_tailor_job(
            job_description=desc,
            job_title=title,
            company=company,
            language=lang,
            is_easy_apply=False,
            applicant_count=None,
            posted_age_hours=24.0,
            previous_companies=seen_companies,
            job_location=location,
            exclude_france=exclude_france,
        )

        if cv_data.get("decision") == "REJECT":
            print(f"   🚫 [Stage 1 REJECT] {cv_data.get('rejection_reason')}")
            applied_ids.add(jid)
            continue

        seen_companies.append(company)
        attempted_companies[comp_low] = attempted_companies.get(comp_low, 0) + 1
        attempted += 1
        prio = int(cv_data.get("priority_score") or 7)
        slug_comp = re.sub(r"[^a-zA-Z0-9]", "_", company).strip("_")[:32]
        cv_name = f"CV_Badroudine_Bacar_{slug_comp}.pdf"
        cv_path = str(output_dir / cv_name)
        gemini.export_tailored_cv_pdf(cv_data, output_path=cv_path, language=lang)

        letter_text = gemini.generate_cover_letter(desc, title, company, language=lang)
        letter_pdf_path = gemini.export_pdf(
            letter_text, title, company, output_dir=str(output_dir), language=lang
        )
        print(f"   ✉️ [Lettre PDF Compilée] {os.path.basename(letter_pdf_path)}")
        temp_letter = output_dir / f"letter_ats_{jid}.txt"
        temp_letter.write_text(letter_text, encoding="utf-8")
        temp_res = output_dir / f"res_ats_{jid}_{uuid.uuid4().hex[:6]}.json"

        # Contact recruteur (email direct dans la fiche) + message motivé dès qu'un email est trouvé (sans seuil de score)
        from .browser_agent import LinkedInBrowserAgent
        emails = LinkedInBrowserAgent.extract_emails_from_text(desc)
        recruiter_contact = {"email": emails[0]} if emails else {}
        outreach_msg = ""
        if recruiter_contact:
            outreach_msg = gemini.generate_short_outreach(company, title, "", desc, language=lang)

        if prepare_only:
            temp_letter.unlink(missing_ok=True)
            prep_reason = (
                f"Dossier prêt (ATS {job['ats_provider'].upper()}) — Score {prio}/10 | "
                f"CV & Lettre PDF dans backend/output/ (0 envoi auto)"
            )
            print(f"   📦 [Mode Préparation ATS] Dossier prêt pour {company} -> Envoi Discord & Supabase (aucun clic auto).")
            entry = {
                "id": jid,
                "company": company,
                "title": title,
                "location": location,
                "url": url,
                "portal_url": url,
                "status": "a_finaliser_manuellement",
                "mode": job["ats_provider"],
                "cv_name": cv_name,
                "priority_score": prio,
                "reason": prep_reason,
                "screenshot": "",
                "date": datetime.now().isoformat(),
            }
            if sb.is_configured():
                sb.upsert_application(entry)
            discord.notify_manual_action_required(
                company=company,
                title=title,
                location=location,
                job_url=url,
                portal_url=url,
                reason=prep_reason,
                screenshot_path=None,
                cv_name=cv_name,
                priority_score=prio,
                recruiter_contact=recruiter_contact,
                outreach_message=outreach_msg,
            )
            processed += 1
            applied_ids.add(jid)
            applied_ids.add(comp_key)
            continue

        cmd = [
            sys.executable,
            str(applicant_script),
            "--url", url,
            "--company", company,
            "--title", title,
            "--cover-letter-file", str(temp_letter),
            "--output-json", str(temp_res),
            "--cv-pdf", cv_path,
        ]
        if headless:
            cmd.append("--headless")
        if not dry_run:
            cmd.append("--auto-submit")
        # Ne pas passer --webhook au sous-processus pour éviter un double message Discord

        res_data: Dict[str, Any] = {}
        try:
            proc = subprocess.run(cmd, timeout=75)
            if temp_res.exists():
                res_data = json.loads(temp_res.read_text(encoding="utf-8"))
                temp_res.unlink(missing_ok=True)
            is_ok = bool(res_data.get("success", False)) and proc.returncode == 0
        except subprocess.TimeoutExpired:
            is_ok = False
            res_data = {"error": "Timeout 75s sur le portail ATS (finalisation manuelle rapide)"}
        except Exception as e:
            is_ok = False
            res_data = {"error": str(e)}
        finally:
            temp_letter.unlink(missing_ok=True)

        status = "en_attente" if is_ok else "a_finaliser_manuellement"
        entry = {
            "id": jid,
            "company": company,
            "title": title,
            "location": location,
            "url": url,
            "portal_url": res_data.get("portal_url", url),
            "status": status,
            "mode": job["ats_provider"],
            "cv_name": cv_name,
            "priority_score": prio,
            "reason": res_data.get("error") or f"ATS {job['ats_provider'].upper()} ({status})",
            "screenshot": res_data.get("screenshot") or "",
            "date": datetime.now().isoformat(),
        }
        if sb.is_configured():
            sb.upsert_application(entry)

        if is_ok:
            processed += 1
            discord.notify_application_success(
                company=company,
                title=title,
                location=location,
                job_url=url,
                screenshot_path=res_data.get("screenshot"),
                next_delay_seconds=10,
                dry_run=dry_run,
                cv_name=cv_name,
                priority_score=prio,
                recruiter_contact=recruiter_contact,
                outreach_message=outreach_msg,
            )
        else:
            discord.notify_manual_action_required(
                company=company,
                title=title,
                location=location,
                job_url=url,
                portal_url=res_data.get("portal_url", url),
                reason=str(res_data.get("error") or "Finalisation manuelle sur ATS"),
                screenshot_path=res_data.get("screenshot"),
                cv_name=cv_name,
                priority_score=prio,
                recruiter_contact=recruiter_contact,
                outreach_message=outreach_msg,
            )

        applied_ids.add(jid)
        applied_ids.add(comp_key)

    print(f"\n✅ [ATS Direct Worker] Cycle terminé : {processed} candidature(s) soumise(s).")
    return processed
