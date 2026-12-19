"""
gemini_agent.py — Module d'inférence LLM & génération de CV / Lettres PDF ATS sur-mesure.

Fonctionnalités :
1. Inférence Gemini Flash-Lite (quota 500 req/jour) avec bascule automatique (failover).
2. Génération de CV 1-page A4 sur-mesure adapté à chaque offre (100% Anglais pour Europe/UE, ou Français si offre FR),
   avec numéro international (+33 7 67 56 07 86), statut Citoyen UE (sans visa), et disponibilité Mars 2027.
3. Génération de lettres de motivation pragmatiques et techniques, sans syntaxe Markdown brute (**).
4. Exportation PDF vectorielle propre via ReportLab compatible 100% ATS.
"""

import os
import re
import json
from pathlib import Path
from typing import Optional, Tuple, Dict, Any, List

import warnings
warnings.filterwarnings("ignore", category=FutureWarning)

try:
    from google import genai
    from google.genai import types
    HAS_GOOGLE_GENAI = True
except ImportError:
    HAS_GOOGLE_GENAI = False

HAS_LEGACY_GENAI = False
if not HAS_GOOGLE_GENAI:
    try:
        import google.generativeai as legacy_genai
        HAS_LEGACY_GENAI = True
    except ImportError:
        pass

try:
    from reportlab.lib.pagesizes import A4, letter
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False


def _markdown_to_reportlab(text: str) -> str:
    """
    Convertit proprement le texte brut / Markdown en balises HTML sécurisées pour ReportLab.
    Élimine totalement les astérisques bruts (**) et les caractères HTML non échappés.
    """
    if not text:
        return ""
    # Suppression des titres Markdown ### et puces isolées
    cleaned = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    cleaned = cleaned.replace("`", "")
    # Échappement XML strict pour ReportLab
    cleaned = cleaned.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # Conversion **gras** -> <b>gras</b> et *italique* -> <i>italique</i>
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", cleaned)
    cleaned = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<i>\1</i>", cleaned)
    # Nettoyage de tout astérisque orphelin restant
    cleaned = cleaned.replace("**", "")
    return cleaned


class GeminiCoverLetterGenerator:
    """Générateur de CV PDF et lettres de motivation sur-mesure avec Gemini Flash-Lite."""

    FALLBACK_MODELS = [
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-flash-latest",
        "gemini-1.5-flash",
    ]

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        candidate_name: str = "Badroudine Bacar",
        candidate_school: str = "EILCO (École d'Ingénieurs du Littoral Côte d'Opale)",
        candidate_phone: str = "+33 7 67 56 07 86",
        candidate_email: str = "badroudinebacar@gmail.com",
    ):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        self.model_name = model_name or os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite") or "gemini-3.1-flash-lite"
        self.candidate_name = candidate_name
        self.candidate_school = candidate_school
        self.candidate_phone = candidate_phone
        self.candidate_email = candidate_email

        if not self.api_key:
            env_file = Path(__file__).resolve().parent.parent.parent / ".env"
            if env_file.exists():
                with open(env_file, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.startswith("GEMINI_API_KEY="):
                            self.api_key = line.strip().split("=", 1)[1].strip("'\"")
                            break

        self.client = None
        if HAS_GOOGLE_GENAI and self.api_key:
            try:
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                print(f"⚠️ [Gemini] Client genai non initialisé: {e}")

        if HAS_LEGACY_GENAI and self.api_key:
            try:
                legacy_genai.configure(api_key=self.api_key)
            except Exception:
                pass

        self.profile = self._load_profile()

        # Métriques de Quotas et Consommation de Tokens (100% Free Tier Google AI Studio)
        self.total_tokens_consumed = 0
        self.total_prompt_tokens = 0
        self.total_candidate_tokens = 0
        self.total_requests_made = 0
        self.last_quota_info: Dict[str, Any] = {}

    def _load_profile(self) -> Dict[str, Any]:
        """Charge le profil vérifié depuis backend/data/sample_profile.json."""
        profile_path = Path(__file__).resolve().parent.parent.parent / "data" / "sample_profile.json"
        if profile_path.exists():
            try:
                with open(profile_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _call_gemini(self, prompt: str, json_mode: bool = False, temperature: float = 0.25) -> Optional[str]:
        """Appelle Gemini avec bascule automatique multi-modèles et comptabilisation des tokens."""
        if not self.api_key:
            return None

        if self.client:
            models_to_try = [self.model_name] + [m for m in self.FALLBACK_MODELS if m != self.model_name]
            for m in models_to_try:
                try:
                    cfg_kwargs: Dict[str, Any] = {
                        "temperature": temperature,
                        "max_output_tokens": 1400,
                    }
                    if json_mode:
                        cfg_kwargs["response_mime_type"] = "application/json"

                    response = self.client.models.generate_content(
                        model=m,
                        contents=prompt,
                        config=types.GenerateContentConfig(**cfg_kwargs),
                    )
                    text = (response.text or "").strip()
                    if not text:
                        continue

                    text = re.sub(r"^```(?:markdown|json)?\s*", "", text)
                    text = re.sub(r"\s*```$", "", text)

                    p_tok = getattr(response.usage_metadata, "prompt_token_count", 0) if hasattr(response, "usage_metadata") else 0
                    c_tok = getattr(response.usage_metadata, "candidates_token_count", 0) if hasattr(response, "usage_metadata") else 0
                    t_tok = getattr(response.usage_metadata, "total_token_count", 0) if hasattr(response, "usage_metadata") else (p_tok + c_tok)

                    self.total_prompt_tokens += p_tok
                    self.total_candidate_tokens += c_tok
                    self.total_tokens_consumed += t_tok
                    self.total_requests_made += 1

                    self.last_quota_info = {
                        "model": m,
                        "prompt_tokens": p_tok,
                        "candidate_tokens": c_tok,
                        "total_tokens": t_tok,
                        "session_total_tokens": self.total_tokens_consumed,
                        "requests_count": self.total_requests_made,
                        "cost_eur": "0.00 € (Free Tier)",
                    }
                    print(f"   📊 [Quota & Conso Tokens] Modèle: {m} | In: {p_tok} | Out: {c_tok} | Session: {self.total_tokens_consumed} tok | Coût: 0.00 €")
                    return text
                except Exception:
                    continue

        if HAS_LEGACY_GENAI:
            for m in self.FALLBACK_MODELS:
                try:
                    model = legacy_genai.GenerativeModel(
                        model_name=m,
                        generation_config={"temperature": temperature, "max_output_tokens": 1400},
                    )
                    response = model.generate_content(prompt)
                    text = (response.text or "").strip()
                    if text:
                        text = re.sub(r"^```(?:markdown|json)?\s*", "", text)
                        text = re.sub(r"\s*```$", "", text)
                        return text
                except Exception:
                    continue
        return None

    # =========================================================================
    # PIPELINE TWO-STAGE : GATEKEEPER STRICT + CV STATELESS & RÉPONSES
    # =========================================================================

    @staticmethod
    def _sanitize_stage2_output(
        parsed: Dict[str, Any],
        company: str,
        job_title: str,
        language: str,
        previous_companies: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Garantit de façon déterministe :
        - Isolation stateless (aucune fuite d'une entreprise précédente)
        - Présence du nom exact de target_company dans professional_summary
        - Absence du nom du candidat dans target_role_subtitle
        - Suppression des tirets cadratins ('—') et des buzzwords robotiques
        """
        comp = (company or "").strip()
        is_fr = language == "fr"

        # 1. Nettoyage du sous-titre (interdiction de répéter 'Badroudine Bacar')
        raw_sub = str(parsed.get("target_role_subtitle") or job_title or "AI & Machine Learning Engineer Intern").strip()
        raw_sub = re.sub(r"\bbadroudine\s+bacar\b[\s:\-\u2014\u2013|]*", "", raw_sub, flags=re.IGNORECASE).strip(" -|—–:")
        if not raw_sub:
            raw_sub = "AI & Machine Learning Engineer Intern"
        subtitle = raw_sub[:110]

        # 2. Nettoyage du résumé (sans em-dash ni buzzwords robotiques)
        raw_sum = str(parsed.get("professional_summary") or "").strip()
        raw_sum = raw_sum.replace("—", ", ").replace("–", "-")
        raw_sum = re.sub(r"\s{2,}", " ", raw_sum)
        banned_buzzwords = [
            r"\bpassionate\b", r"\bdynamic\b", r"\bsynergy\b", r"\bcutting[\s-]edge\b",
            r"\baccomplished\b", r"\bleveraged\b", r"\bdelve\b", r"\bproven expertise\b",
        ]
        for bw in banned_buzzwords:
            raw_sum = re.sub(bw, "", raw_sum, flags=re.IGNORECASE)
        raw_sum = re.sub(r"\s+([,.;:])", r"\1", raw_sum)
        raw_sum = re.sub(r"\s{2,}", " ", raw_sum).strip()

        # 3. Contrôle anti-contamination stateless (fuite d'une entreprise précédente)
        leaked = False
        if previous_companies and raw_sum:
            sum_low = raw_sum.lower()
            comp_low = comp.lower()
            for prev in previous_companies:
                p_clean = (prev or "").strip().lower()
                if len(p_clean) >= 4 and p_clean != comp_low and p_clean not in comp_low and p_clean in sum_low:
                    leaked = True
                    break

        if not raw_sum or leaked:
            if is_fr:
                raw_sum = (
                    f"Élève-ingénieur en dernière année à l'EILCO (parcours IA, issu de CPGE TSI, TOEIC 905/990 C1), "
                    f"disponible dès mars 2027 pour un stage de 6 mois chez {comp}. "
                    f"Expérience concrète en pipelines LLM/RAG, vision par ordinateur embarquée et architectures backend Python/C#/Docker."
                )
            else:
                raw_sum = (
                    f"Final-year Computer Engineering student majoring in AI at EILCO (CPGE TSI background, TOEIC 905/990 C1), "
                    f"seeking a 6-month end-of-studies internship starting March 2027 at {comp}. "
                    f"Hands-on experience building LLM/RAG pipelines, on-device Computer Vision, and scalable FastAPI/.NET/Docker backends."
                )
        elif comp and comp.lower() not in raw_sum.lower():
            # Injection propre du nom exact de l'entreprise cible
            if is_fr:
                raw_sum = raw_sum.rstrip(".") + f", pour contribuer aux projets techniques de {comp}."
            else:
                raw_sum = raw_sum.rstrip(".") + f", ready to contribute to engineering initiatives at {comp}."

        # 4. Normalisation des compétences mises en avant et réponses standardisées
        hl_skills = parsed.get("highlighted_skills_order")
        if not isinstance(hl_skills, list):
            hl_skills = []
        hl_skills = [str(s).strip() for s in hl_skills if str(s).strip()][:15]

        ans = parsed.get("custom_application_answers")
        if not isinstance(ans, dict):
            ans = {}
        availability = str(ans.get("availability") or "Available full-time starting March 2027 for a 6-month end-of-studies internship (Master's thesis / PFE).").replace("—", "-")
        visa_status = str(ans.get("visa_status") or "French / EU citizen - full right to work across the EU/EEA without visa sponsorship.").replace("—", "-")

        return {
            "target_company": comp,
            "target_role_subtitle": subtitle,
            "professional_summary": raw_sum,
            "highlighted_skills_order": hl_skills,
            "custom_application_answers": {
                "availability": availability,
                "visa_status": visa_status,
            },
        }

    def evaluate_and_tailor_job(
        self,
        job_description: str,
        job_title: str,
        company: str,
        language: str = "en",
        is_easy_apply: bool = True,
        applicant_count: Optional[int] = None,
        posted_age_hours: Optional[float] = None,
        previous_companies: Optional[List[str]] = None,
        job_location: str = "",
        exclude_france: bool = True,
    ) -> Dict[str, Any]:
        """
        Exécute le pipeline strict Two-Stage en un seul appel Gemini JSON :
        - STAGE 1 : Gatekeeper Filter (6 règles éliminatoires)
        - STAGE 2 : Génération stateless du CV adapté et des réponses standardisées
        """
        lang_code = "fr" if language == "fr" else "en"
        fallback = self._fallback_cv_data(job_description, job_title, company, lang_code)

        if not self.api_key:
            sanitized = self._sanitize_stage2_output(
                {
                    "target_role_subtitle": fallback["tailoredTitle"],
                    "professional_summary": fallback["tailoredSummary"],
                    "highlighted_skills_order": [],
                },
                company=company,
                job_title=job_title,
                language=lang_code,
                previous_companies=previous_companies,
            )
            fallback.update(sanitized)
            fallback["decision"] = "PASS"
            fallback["rejection_reason"] = None
            fallback["priority_score"] = 6
            fallback["tailoredTitle"] = sanitized["target_role_subtitle"]
            fallback["tailoredSummary"] = sanitized["professional_summary"]
            return fallback

        lang_instruction = (
            "Write `target_role_subtitle` and `professional_summary` in crisp engineering FRENCH."
            if lang_code == "fr"
            else "Write `target_role_subtitle` and `professional_summary` ENTIRELY in crisp, fluent engineering ENGLISH."
        )

        app_count_str = str(applicant_count) if applicant_count is not None else "unknown"
        age_str = f"{posted_age_hours:.1f}" if posted_age_hours is not None else "unknown"

        france_rule_text = (
            "0. Located in France (MANDATORY EILCO RULE): Immediately REJECT any internship physically located in France "
            "(ANY French city, suburb, or town — e.g., Paris, Châtillon, Le Plessis-Robinson, Bourges, Olivet, Nancy, "
            "Aix-en-Provence, Vélizy, Saclay, Lyon, Toulouse, Lille, Nantes, Grenoble, etc., EVEN IF the word 'France' is "
            "omitted from job_location). Only roles located OUTSIDE France (Switzerland, Luxembourg, Belgium, Germany, "
            "Netherlands, Nordics, UK, Spain, Greece, Finland, Italy, Ireland, Austria, Poland, Portugal, Remote EU outside France) may PASS.\n"
            if exclude_france
            else ""
        )

        prompt = f"""You are an autonomous Technical Recruiter & AI Application Agent acting on behalf of Badroudine Bacar, a final-year Computer Science & Artificial Intelligence engineering student (ING3 / MSc equivalent, graduating 2027) at EILCO (France).

Your mission is to execute a strict two-stage pipeline for this scraped job listing:
STAGE 1: STRICT GATEKEEPER FILTER (Pass/Fail)
STAGE 2: STATELESS TAILORED CV GENERATION (Only if Stage 1 = PASS)

====================================================================
STAGE 1: STRICT GATEKEEPER FILTER (EVALUATE BEFORE ANY APPLICATION)
====================================================================
Immediately REJECT ("decision": "REJECT") if the job listing triggers ANY of these red flags:
{france_rule_text}1. Unpaid / Exploitative Terms: Any mention of "unpaid", "no financial compensation", "volunteer", "expenses only", or multi-month unpaid part-time pre-periods (e.g., Gaddr-style arrangements). A 5-6 month full-time Master's internship MUST be paid.
2. Paid Placement Agencies / Talent Brokers: Any study-abroad or internship agency charging candidate fees or packages (e.g., "placement support programme", "Basic Package", "All-Inclusive Package", Bali Interns) or not hiring directly for its own engineering team.
3. Incompatible Duration or Start Date (BE FLEXIBLE ON STARTUPS):
   - ONLY reject duration if it is STRICTLY fixed under 4 months with NO possibility of 5-6 months (e.g., fixed 10-12 week summer-only program) OR strictly 12+ months fixed graduate traineeship.
   - DO NOT reject flexible ranges like "3-6 months", "min. 3 months", "4-6 months", or unspecified duration (PASS them!).
   - ONLY reject start date if it is STRICTLY fixed to Summer June-September 2027 only. DO NOT reject flexible windows like "ASAP", "January-March 2027", "Q1 2027", "Flexible", or unspecified start dates (startups routinely adjust for a March 2027 PFE start).
4. Non-Technical / Pseudo-AI Roles: Roles focused on HR/recruiting, sales, marketing, purely non-technical consulting, training material creation, or no-code tool administration without software/ML engineering responsibilities.
5. Mandatory Local Language Fluency: Any requirement for fluency/C1/native proficiency in German, Dutch, Spanish, Finnish, Polish, or local languages other than English or French.
6. Saturated Old Easy Apply Listings: If is_easy_apply == true AND applicant_count >= 100 AND posted_age_hours > 96, REJECT.
   - EXCEPTION: Do NOT reject 100+ applicants if posted_age_hours <= 48 OR if is_easy_apply == false (external ATS such as Workday, Greenhouse, Lever, Ashby, SmartRecruiters).

====================================================================
STAGE 2: STATELESS CV & ANSWER GENERATION (ONLY IF DECISION == "PASS")
====================================================================
CRITICAL STATELESSNESS RULE:
- Treat this job evaluation as a 100% isolated session. NEVER carry over company names, job titles, or summary sentences from any other job.
- Verify that the target company name inside `professional_summary` matches "{company}" 100%.

CANDIDATE GROUND TRUTH (DO NOT HALLUCINATE FACTS):
- Full Name: Badroudine Bacar
- Education: Master of Science in Computer Engineering - Major in Artificial Intelligence (2024-2027), EILCO Graduate School of Engineering, Calais, France | Preparatory Classes CPGE TSI (2022-2024), Lycee Antonin Artaud, Marseille, France.
- Languages: French (Native), English (C1 - TOEIC 905/990).
- Core Technical Stack: Python, C#, TypeScript, SQL, PHP | PyTorch, ONNX Runtime (INT8/FP32), TensorFlow Lite, Hugging Face (WavLM), Scikit-learn, Computer Vision (MediaPipe, Grad-CAM XAI, Google ML Kit OCR), RAG Pipelines, Word2Vec / Gensim, LLM Orchestration | MLflow, DVC, Evidently AI, FastAPI, .NET Core, Next.js / React, Docker, Pytest, GCP (Firestore, Cloud Functions), Supabase, Git, CI/CD, Linux/WSL2.
- Verified Experience & Projects:
  1. Founder & Lead Software Developer (Jun 2026 - Sep 2026) at Etiquette Jaune (Entrepreneurial Internship PEPITE): On-device Computer Vision OCR (Google ML Kit) + serverless TypeScript / Cloud Functions / Firestore backend.
  2. PhaseGuard / VoxSync-Forensics (github.com/Badrouuu/PhaseGuard): Multimodal Audio-Video Deepfake Forensics fusing WavLM-base+ audio and ResNet-18/BiGRU MediaPipe lip-ROI encoders via 4-head Bidirectional Cross-Attention (6.37% EER / 0.9842 AUC on speaker-disjoint LAV-DF; 0.9850 AUC under H.264/AAC compression), ONNX Runtime INT8 quantization (-60% model size, -75% CPU P95 latency; 88.7 ms P95 GPU), Grad-CAM & Mel-spectrogram XAI, MLflow, Dockerized FastAPI (REST/WebSocket), React/Vite dashboard.
  3. End-to-End MLOps Churn Prediction Pipeline (github.com/Badrouuu/mlops-churn-project): Reproducible Scikit-learn training & versioning with DVC and MLflow, containerized FastAPI/Uvicorn REST serving (Docker), Evidently AI data-drift monitoring, and Pytest/GitHub Actions CI/CD.
  4. Antigravity / ResumeSquad (github.com/Badrouuu/ResumeSquad): Autonomous LLM & RAG pipeline using Google Gemini API, Playwright automation, structured JSON schemas, Supabase, and Next.js/TypeScript.
  5. VectorWord / Guess-What (github.com/Badrouuu/Guess-What): FastAPI semantic search backend computing cosine similarity across multilingual Word2Vec embeddings + Docker, Next.js 15, Supabase.
  6. EILCO Project Management Platform (PIC): Relational SQL database design and backend ingestion pipeline for automated academic scheduling.
  7. Draw1: C# / .NET Core / Entity Framework Core / SQLite REST API with Swagger and Angular frontend.

FORMATTING CONSTRAINTS:
- {lang_instruction}
- Output strictly valid JSON matching the schema below.
- Do NOT repeat "Badroudine Bacar" inside `target_role_subtitle` (output ONLY the role title).
- Keep `professional_summary` to 2-3 crisp, factual sentences mentioning "{company}" accurately, WITHOUT robotic buzzwords ("passionate", "dynamic", "synergy", "cutting-edge") and WITHOUT em-dashes ("—").

CURRENT JOB LISTING:
- company_name: {company}
- job_title: {job_title}
- job_location: {job_location or "unknown"}
- is_easy_apply: {str(is_easy_apply).lower()}
- applicant_count: {app_count_str}
- posted_age_hours: {age_str}
- description:
{job_description[:3200]}

OUTPUT STRICTLY VALID JSON:
{{
  "decision": "PASS" or "REJECT",
  "rejection_reason": "string or null",
  "priority_score": 1-10,
  "target_company": "{company}",
  "target_role_subtitle": "Role title ONLY (no candidate name)",
  "professional_summary": "Tailored 2-3 sentence summary mentioning {company} accurately, no em-dashes",
  "highlighted_skills_order": ["ordered list of matching skills from candidate stack"],
  "topProjectNames": ["PhaseGuard", "End-to-End MLOps", "Antigravity"],
  "custom_application_answers": {{
    "availability": "Available full-time starting March 2027 for a 6-month end-of-studies internship (Master's thesis / PFE).",
    "visa_status": "French / EU citizen - full right to work across the EU/EEA without visa sponsorship."
  }}
}}"""

        raw_json = self._call_gemini(prompt, json_mode=True, temperature=0.15)
        if not raw_json:
            sanitized = self._sanitize_stage2_output(
                {
                    "target_role_subtitle": fallback["tailoredTitle"],
                    "professional_summary": fallback["tailoredSummary"],
                    "highlighted_skills_order": [],
                },
                company=company,
                job_title=job_title,
                language=lang_code,
                previous_companies=previous_companies,
            )
            fallback.update(sanitized)
            fallback["decision"] = "PASS"
            fallback["rejection_reason"] = None
            fallback["priority_score"] = 6
            fallback["tailoredTitle"] = sanitized["target_role_subtitle"]
            fallback["tailoredSummary"] = sanitized["professional_summary"]
            return fallback

        try:
            parsed = json.loads(raw_json)
            if not isinstance(parsed, dict):
                raise ValueError("Réponse JSON non-objet")

            decision = str(parsed.get("decision") or "PASS").strip().upper()
            if decision == "REJECT":
                reason = str(parsed.get("rejection_reason") or "Critère éliminatoire Stage 1").strip()
                return {
                    "decision": "REJECT",
                    "rejection_reason": reason,
                    "priority_score": 0,
                    "target_company": company,
                }

            sanitized = self._sanitize_stage2_output(
                parsed,
                company=company,
                job_title=job_title,
                language=lang_code,
                previous_companies=previous_companies,
            )

            # Ordonnancement des Top 3 projets vérifiés
            top_names = parsed.get("topProjectNames", [])
            if isinstance(top_names, list) and len(top_names) >= 2:
                all_projs = {p["name"]: p for p in fallback["allProjects"]}
                ordered = []
                for n in top_names:
                    for k, v in all_projs.items():
                        if str(n).lower()[:10] in k.lower() and v not in ordered:
                            ordered.append(v)
                for p in fallback["allProjects"]:
                    if len(ordered) < 3 and p not in ordered:
                        ordered.append(p)
                if ordered:
                    fallback["projects"] = ordered[:3]

            try:
                prio_score = max(1, min(10, int(parsed.get("priority_score", 7))))
            except Exception:
                prio_score = 7

            fallback.update(sanitized)
            fallback["decision"] = "PASS"
            fallback["rejection_reason"] = None
            fallback["priority_score"] = prio_score
            fallback["tailoredTitle"] = sanitized["target_role_subtitle"]
            fallback["tailoredSummary"] = sanitized["professional_summary"]
            print(
                f"   🧬 [Stage 1 PASS | Score {prio_score}/10] Titre: {fallback['tailoredTitle']} | "
                f"Skills: {fallback['highlighted_skills_order'][:5]} | Top1: {fallback['projects'][0]['name'][:30]}"
            )
            return fallback
        except Exception as e:
            print(f"   ⚠️ [Stage 1/2 Fallback] Erreur parsing JSON ({e}), utilisation du profil vérifié.")
            sanitized = self._sanitize_stage2_output(
                {
                    "target_role_subtitle": fallback["tailoredTitle"],
                    "professional_summary": fallback["tailoredSummary"],
                    "highlighted_skills_order": [],
                },
                company=company,
                job_title=job_title,
                language=lang_code,
                previous_companies=previous_companies,
            )
            fallback.update(sanitized)
            fallback["decision"] = "PASS"
            fallback["rejection_reason"] = None
            fallback["priority_score"] = 6
            fallback["tailoredTitle"] = sanitized["target_role_subtitle"]
            fallback["tailoredSummary"] = sanitized["professional_summary"]
            return fallback

    # =========================================================================
    # GÉNÉRATION DE CV SUR-MESURE ADAPTÉ À L'OFFRE (JSON + PDF A4 ATS)
    # =========================================================================

    def generate_tailored_cv_data(
        self,
        job_description: str,
        job_title: str,
        company: str,
        language: str = "en",
    ) -> Dict[str, Any]:
        """
        Adapte le résumé professionnel et sélectionne/ordonne les Top 3 projets vérifiés
        pour maximiser le score ATS de l'offre ciblée sans aucune hallucination.
        """
        lang_code = "fr" if language == "fr" else "en"
        fallback = self._fallback_cv_data(job_description, job_title, company, lang_code)

        if not self.api_key:
            return fallback

        lang_rule = (
            "Rédige intégralement en FRANÇAIS technique soigné."
            if lang_code == "fr"
            else "Write ENTIRELY in crisp, fluent engineering ENGLISH (zero French words)."
        )

        prompt = f"""Tu es l'ingénieur CV ATS de Badroudine Bacar.
Adapte STRICTEMENT le titre ciblé, le résumé professionnel (3 lignes max), et ordonne les 3 projets vérifiés les plus pertinents pour cette offre.
NE CHANGE JAMAIS les faits, dates, écoles, entreprises ou métriques. N'invente AUCUNE expérience.
Mots BANNIS : "Accomplished", "measured by", "significantly", "robust", "leveraged", "utilizing", "cutting-edge", "delve", "proven expertise".
{lang_rule}

POOL DE PROJETS VÉRIFIÉS (utilise uniquement ces noms exacts) :
1. "PhaseGuard / VoxSync-Forensics — Multimodal Deepfake Forensics" (2026 | AI & Deep Learning Engineer | PyTorch, WavLM, ResNet-18, BiGRU, Cross-Attention, MediaPipe, Grad-CAM XAI, ONNX INT8, MLflow, FastAPI, Docker, React/Vite)
2. "End-to-End MLOps Churn Prediction Pipeline" (2026 | MLOps & ML Engineer | Python, Scikit-learn, MLflow, DVC, Evidently AI, FastAPI, Docker, Pytest, GitHub Actions)
3. "Antigravity — Autonomous LLM & RAG Pipeline" (2026 | Lead AI Engineer | Python, FastAPI, Google Gemini API, Pydantic v2, Playwright, Next.js, Supabase, Docker)
4. "VectorWord / Guess-What — Semantic Search Engine" (2026 | Full-Stack & ML Engineer | Python, FastAPI, Gensim Word2Vec, NumPy, Docker, Supabase, Next.js 15, TypeScript)
5. "EILCO Project Management & Scheduling Platform (PIC)" (2026 | Backend & Database Engineer | SQL, Python, FastAPI, Pandas, PostgreSQL)
6. "Draw1 — Full-Stack Card Game Simulator" (2025 - 2026 | Software Engineer | C#, .NET Core, Entity Framework Core, SQLite, Angular, Godot)

OFFRE CIBLE :
Entreprise : {company}
Poste : {job_title}
Description :
{job_description[:2500]}

Renvoie STRICTEMENT un JSON valide avec cette structure exacte :
{{
  "tailoredTitle": "Titre exact adapté au poste (ex: Computer Vision & Edge AI Engineer Intern)",
  "tailoredSummary": "Résumé professionnel percutant de 2-3 phrases aligné sur les mots-clés exacts de l'offre (mentionner EILCO final-year AI engineering student, CPGE TSI, TOEIC 905/990 C1, availability March 2027 6-month internship).",
  "topProjectNames": ["Nom exact projet 1", "Nom exact projet 2", "Nom exact projet 3"],
  "skillsPriority": ["ai", "languages", "backend"]
}}"""

        raw_json = self._call_gemini(prompt, json_mode=True, temperature=0.2)
        if not raw_json:
            return fallback

        try:
            parsed = json.loads(raw_json)
            if isinstance(parsed, dict) and parsed.get("tailoredTitle") and parsed.get("tailoredSummary"):
                fallback["tailoredTitle"] = str(parsed["tailoredTitle"]).strip()[:110]
                fallback["tailoredSummary"] = str(parsed["tailoredSummary"]).strip()
                top_names = parsed.get("topProjectNames", [])
                if isinstance(top_names, list) and len(top_names) >= 2:
                    all_projs = {p["name"]: p for p in fallback["allProjects"]}
                    ordered = []
                    for n in top_names:
                        for k, v in all_projs.items():
                            if n.lower()[:12] in k.lower() and v not in ordered:
                                ordered.append(v)
                    for p in fallback["allProjects"]:
                        if len(ordered) < 3 and p not in ordered:
                            ordered.append(p)
                    if ordered:
                        fallback["projects"] = ordered[:3]
                prio = parsed.get("skillsPriority", [])
                if isinstance(prio, list):
                    valid_buckets = [b for b in prio if b in ("ai", "languages", "backend")]
                    for b in ("ai", "languages", "backend"):
                        if b not in valid_buckets:
                            valid_buckets.append(b)
                    fallback["skillsPriority"] = valid_buckets[:3]
                print(f"   🧬 [CV Sur-Mesure] Titre: {fallback['tailoredTitle']} | Ordre skills: {fallback.get('skillsPriority')} | Top1: {fallback['projects'][0]['name'][:32]}")
            return fallback
        except Exception:
            return fallback

    def _fallback_cv_data(
        self,
        job_description: str,
        job_title: str,
        company: str,
        language: str = "en",
    ) -> Dict[str, Any]:
        """Construit les données CV adaptées de façon déterministe à partir du profil vérifié."""
        desc_lower = f"{job_title} {job_description}".lower()
        is_vision = any(k in desc_lower for k in ("vision", "image", "opencv", "ocr", "edge", "camera", "sensor", "video"))
        is_se = any(k in desc_lower for k in ("full stack", "fullstack", "backend", "software engineer", ".net", "c#", "typescript", "react", "next"))
        is_data = any(k in desc_lower for k in ("data", "sql", "analytics", "pipeline", "etl"))

        if language == "fr":
            if is_vision:
                t_title = "Élève-Ingénieur IA & Vision par Ordinateur — Stage PFE (6 mois)"
            elif is_se:
                t_title = "Élève-Ingénieur Software & IA / Backend — Stage PFE (6 mois)"
            elif is_data:
                t_title = "Élève-Ingénieur Data & Machine Learning — Stage PFE (6 mois)"
            else:
                t_title = "Élève-Ingénieur Intelligence Artificielle & Machine Learning — Stage PFE (6 mois)"

            t_summary = (
                "Élève-ingénieur en dernière année à l'EILCO (spécialité IA & Data Science, issu de CPGE TSI), "
                "certifié TOEIC 905/990 (Niveau C1). Expérience concrète en conception de pipelines RAG/LLM, "
                "vision par ordinateur embarquée, APIs FastAPI et déploiement Docker. "
                "Disponible dès mars 2027 pour un stage PFE de 6 mois."
            )
            all_projects = [
                {
                    "name": "PhaseGuard / VoxSync-Forensics — Détection Multimodale de Deepfakes",
                    "role": "AI & Deep Learning Engineer",
                    "period": "2026",
                    "bullets": [
                        "Conception d'une fusion cross-modale (audio WavLM-base+ et visuel ResNet-18/BiGRU + MediaPipe ROI labiale) par Cross-Attention bidirectionnelle : EER 6,37 % / AUC 0,9842 sur LAV-DF speaker-disjoint (AUC 0,9850 sous compression H.264/AAC).",
                        "Quantification ONNX Runtime INT8 (-60 % taille modèle à 163 Mo, -75 % latence P95 CPU ; 88,7 ms P95 GPU) avec Grad-CAM XAI, MLflow, API FastAPI Dockerisée (REST/WebSocket) et dashboard React/Vite.",
                    ],
                    "tech": "PyTorch, ONNX INT8, WavLM, ResNet-18, MediaPipe, Grad-CAM, MLflow, FastAPI, Docker, React",
                },
                {
                    "name": "Antigravity — Pipeline Autonome LLM & RAG",
                    "role": "Lead AI Engineer",
                    "period": "2026",
                    "bullets": [
                        "Conception d'un pipeline automatisé de matching d'offres et de génération de documents sous Google Gemini API, schémas JSON stricts Pydantic v2 et Few-Shot Prompting.",
                        "Développement de couches d'extraction de contexte et de validation pour aligner précisément le profil technique sur les exigences ciblées sans hallucination.",
                    ],
                    "tech": "Python, FastAPI, Google Gemini API, Pydantic v2, LaTeX, Docker",
                },
                {
                    "name": "VectorWord / Guess-What — Moteur de Recherche Sémantique",
                    "role": "Full-Stack & ML Engineer",
                    "period": "2026",
                    "bullets": [
                        "Architecture d'un backend d'inférence FastAPI calculant la similarité cosinus sur des espaces vectoriels Word2Vec multilingues avec mise en cache mémoire (< 40ms).",
                        "Conteneurisation Docker et déploiement complet avec Next.js 15, TypeScript et Supabase pour la synchronisation d'état temps réel.",
                    ],
                    "tech": "Python, FastAPI, Gensim (Word2Vec), NumPy, Docker, Supabase, Next.js 15",
                },
                {
                    "name": "Plateforme de Planification & Gestion de Projets EILCO (PIC)",
                    "role": "Backend & Database Engineer",
                    "period": "2026",
                    "bullets": [
                        "Modélisation du schéma relationnel SQL/PostgreSQL et du pipeline d'ingestion Python/Pandas automatisant la planification des soutenances et l'export des notes.",
                    ],
                    "tech": "SQL, PostgreSQL, Python, FastAPI, Pandas",
                },
                {
                    "name": "Draw1 — Simulateur de Jeu Full-Stack & API REST",
                    "role": "Software Engineer",
                    "period": "2025 - 2026",
                    "bullets": [
                        "Développement d'une API RESTful en C# (.NET Core, Entity Framework Core, SQLite) avec documentation Swagger, interfacée avec un frontend Angular et un client Godot.",
                    ],
                    "tech": "C#, .NET Core, Entity Framework Core, SQLite, Angular, Godot",
                },
                {
                    "name": "Pipeline MLOps de Prédiction de Churn (End-to-End)",
                    "role": "MLOps & ML Engineer",
                    "period": "2026",
                    "bullets": [
                        "Conception d'un pipeline ML reproductible (Scikit-learn RandomForest) avec versionnement des données sous DVC, suivi d'expériences MLflow et monitoring du data drift via Evidently AI.",
                        "Conteneurisation Docker de l'API d'inférence FastAPI/Uvicorn avec validation Pydantic v2 et tests automatisés Pytest/HTTPX sous GitHub Actions CI/CD.",
                    ],
                    "tech": "Python, Scikit-learn, MLflow, DVC, Evidently AI, FastAPI, Docker, Pytest, CI/CD",
                },
            ]
        else:
            if is_vision:
                t_title = "Computer Vision & AI Engineering Intern (6-Month MSc Thesis / PFE)"
            elif is_se:
                t_title = "Software & AI Engineering Intern (Python / Backend / Full-Stack)"
            elif is_data:
                t_title = "Data & Machine Learning Engineering Intern (6-Month MSc Internship)"
            else:
                t_title = "AI & Machine Learning Engineer Intern (6-Month MSc Internship)"

            t_summary = (
                "Final-year MSc Engineering student at EILCO specializing in Artificial Intelligence and Data Science "
                "(CPGE TSI Mathematics & Engineering foundation, TOEIC 905/990 CEFR C1). Experienced in building PyTorch ML/Vision models, "
                "LLM/RAG pipelines, high-throughput FastAPI microservices, and Docker deployments. "
                "EU Citizen available March 2027 for a 6-month end-of-studies internship."
            )
            all_projects = [
                {
                    "name": "PhaseGuard / VoxSync-Forensics — Multimodal Deepfake Forensics",
                    "role": "AI & Deep Learning Engineer",
                    "period": "2026",
                    "bullets": [
                        "Built a multimodal deepfake detection system fusing WavLM-base+ audio and ResNet-18/BiGRU MediaPipe lip-ROI encoders via 4-head Bidirectional Cross-Attention: 6.37% EER / 0.9842 AUC on speaker-disjoint LAV-DF (0.9850 AUC under H.264/AAC compression).",
                        "Quantized inference to ONNX Runtime INT8 (-60% model size to 163 MB, -75% CPU P95 latency; 88.7 ms P95 GPU) with Grad-CAM & Mel-spectrogram XAI, MLflow tracking, Dockerized FastAPI (REST/WebSocket), and React/Vite dashboard.",
                    ],
                    "tech": "PyTorch, ONNX INT8, WavLM, ResNet-18, MediaPipe, Grad-CAM, MLflow, FastAPI, Docker, React",
                },
                {
                    "name": "Antigravity — Autonomous LLM & RAG Pipeline",
                    "role": "Lead AI Engineer",
                    "period": "2026",
                    "bullets": [
                        "Engineered an automated job-matching and document-generation pipeline using Google Gemini API, strict Pydantic v2 JSON schemas, and few-shot prompting to enforce zero-hallucination output.",
                        "Built automated validation and context-extraction layers to parse unstructured technical specifications and align candidate competencies against target requirements.",
                    ],
                    "tech": "Python, FastAPI, Google Gemini API, Pydantic v2, LaTeX, Docker",
                },
                {
                    "name": "VectorWord / Guess-What — Semantic Search Engine",
                    "role": "Full-Stack & ML Engineer",
                    "period": "2026",
                    "bullets": [
                        "Architected a FastAPI inference backend serving real-time cosine similarity queries across multilingual Word2Vec embeddings with in-memory model caching (< 40ms latency).",
                        "Containerized and deployed the full-stack application using Docker, Railway, Next.js 15, TypeScript, and Supabase for real-time state synchronization.",
                    ],
                    "tech": "Python, FastAPI, Gensim (Word2Vec), NumPy, Docker, Supabase, Next.js 15, TypeScript",
                },
                {
                    "name": "EILCO Project Management & Scheduling Platform (PIC)",
                    "role": "Backend & Database Engineer",
                    "period": "2026",
                    "bullets": [
                        "Designed the relational SQL/PostgreSQL database schema and Python/Pandas ingestion pipeline to parse academic records and automate defense scheduling and grade exports.",
                    ],
                    "tech": "SQL, PostgreSQL, Python, FastAPI, Pandas",
                },
                {
                    "name": "Draw1 — Full-Stack Card Game Simulator",
                    "role": "Software Engineer",
                    "period": "2025 - 2026",
                    "bullets": [
                        "Built a RESTful API in C# (.NET Core, Entity Framework Core, SQLite) with OpenAPI/Swagger documentation, integrated with an Angular frontend and Godot simulation client.",
                    ],
                    "tech": "C#, .NET Core, Entity Framework Core, SQLite, Angular, Godot",
                },
                {
                    "name": "End-to-End MLOps Churn Prediction Pipeline",
                    "role": "MLOps & ML Engineer",
                    "period": "2026",
                    "bullets": [
                        "Built a reproducible Scikit-learn training pipeline with DVC dataset versioning, MLflow experiment tracking, and Evidently AI data-drift monitoring.",
                        "Containerized a FastAPI/Uvicorn inference API in Docker with Pydantic v2 schema validation and automated Pytest/HTTPX CI tests via GitHub Actions.",
                    ],
                    "tech": "Python, Scikit-learn, MLflow, DVC, Evidently AI, FastAPI, Docker, Pytest, CI/CD",
                },
            ]

        is_mlops = any(k in desc_lower for k in ("mlops", "mlflow", "devops", "cloud", "docker", "drift", "monitoring", "production ml", "deployment", "onnx", "quantization"))
        if is_vision:
            selected = [all_projects[0], all_projects[5], all_projects[1]]
            skills_prio = ["ai", "backend", "languages"]
        elif is_mlops:
            selected = [all_projects[0], all_projects[5], all_projects[1]]
            skills_prio = ["backend", "ai", "languages"]
        elif is_se:
            selected = [all_projects[2], all_projects[4], all_projects[0]]
            skills_prio = ["backend", "languages", "ai"]
        elif is_data:
            selected = [all_projects[5], all_projects[0], all_projects[3]]
            skills_prio = ["languages", "ai", "backend"]
        else:
            selected = [all_projects[0], all_projects[1], all_projects[5]]
            skills_prio = ["ai", "backend", "languages"]

        return {
            "tailoredTitle": t_title,
            "tailoredSummary": t_summary,
            "allProjects": all_projects,
            "projects": selected,
            "skillsPriority": skills_prio,
        }

    def export_tailored_cv_pdf(
        self,
        cv_data: Dict[str, Any],
        output_path: str,
        language: str = "en",
    ) -> str:
        """
        Compile un CV PDF vectoriel 1-page A4 complet, dense et compatible 100% ATS via ReportLab.
        Garantit : vrai numéro (+33 7 67 56 07 86), disponibilité Mars 2027, statut Citoyen UE (sans visa),
        et aucune page à moitié vide.
        """
        if not HAS_REPORTLAB:
            return output_path

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        is_fr = language == "fr"

        doc = SimpleDocTemplate(
            output_path,
            pagesize=A4,
            rightMargin=28,
            leftMargin=28,
            topMargin=22,
            bottomMargin=20,
        )

        styles = getSampleStyleSheet()
        navy = colors.HexColor("#1E3A8A")
        dark = colors.HexColor("#1F2937")
        muted = colors.HexColor("#4B5563")
        line_col = colors.HexColor("#CBD5E1")

        name_st = ParagraphStyle("Name", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=18, leading=21, textColor=navy, alignment=TA_CENTER, spaceAfter=2)
        role_st = ParagraphStyle("Role", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor=dark, alignment=TA_CENTER, spaceAfter=2)
        avail_st = ParagraphStyle("Avail", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=9, leading=11.5, textColor=navy, alignment=TA_CENTER, spaceAfter=3)
        contact_st = ParagraphStyle("Contact", parent=styles["Normal"], fontName="Helvetica", fontSize=8.5, leading=11, textColor=muted, alignment=TA_CENTER, spaceAfter=6)
        summary_st = ParagraphStyle("Summary", parent=styles["Normal"], fontName="Helvetica", fontSize=8.8, leading=11.8, textColor=dark, spaceAfter=4)
        sec_st = ParagraphStyle("Section", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=10, leading=12, textColor=navy, spaceBefore=5, spaceAfter=2)
        item_head_st = ParagraphStyle("ItemHead", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=9, leading=11.5, textColor=dark, spaceBefore=3, spaceAfter=1)
        item_sub_st = ParagraphStyle("ItemSub", parent=styles["Normal"], fontName="Helvetica-Oblique", fontSize=8.5, leading=11, textColor=muted, spaceAfter=1.5)
        bullet_st = ParagraphStyle("Bullet", parent=styles["Normal"], fontName="Helvetica", fontSize=8.5, leading=11.2, textColor=dark, leftIndent=10, firstLineIndent=-7, spaceAfter=1.5)
        skill_st = ParagraphStyle("Skill", parent=styles["Normal"], fontName="Helvetica", fontSize=8.5, leading=11.4, textColor=dark, spaceAfter=2)

        elements: List[Any] = []

        # --- EN-TÊTE ---
        elements.append(Paragraph(self.candidate_name.upper(), name_st))
        elements.append(Paragraph(_markdown_to_reportlab(cv_data.get("tailoredTitle", "AI & Machine Learning Engineer Intern")), role_st))

        if is_fr:
            avail_line = "Disponible Mars 2027 – Stage de Fin d'Études (PFE) 6 mois | Citoyen UE (Aucun Visa Requis) | Mobilité Europe & Suisse"
            contact_line = (
                f'France &nbsp;|&nbsp; <a href="tel:+33767560786" color="#1E3A8A">+33 7 67 56 07 86</a> &nbsp;|&nbsp; '
                f'<a href="mailto:{self.candidate_email}" color="#1E3A8A">{self.candidate_email}</a> &nbsp;|&nbsp; '
                f'<a href="https://www.linkedin.com/in/badroudine-bacar/" color="#1E3A8A">LinkedIn</a> &nbsp;|&nbsp; '
                f'<a href="https://github.com/Badrouuu" color="#1E3A8A">GitHub</a>'
            )
        else:
            avail_line = "Available March 2027 – 6-Month End-of-Studies Internship | EU Citizen (No Visa Sponsorship Required)"
            contact_line = (
                f'Open to Relocation (EU &amp; Switzerland) &nbsp;|&nbsp; '
                f'<a href="tel:+33767560786" color="#1E3A8A">+33 7 67 56 07 86</a> &nbsp;|&nbsp; '
                f'<a href="mailto:{self.candidate_email}" color="#1E3A8A">{self.candidate_email}</a> &nbsp;|&nbsp; '
                f'<a href="https://www.linkedin.com/in/badroudine-bacar/" color="#1E3A8A">LinkedIn</a> &nbsp;|&nbsp; '
                f'<a href="https://github.com/Badrouuu" color="#1E3A8A">GitHub</a>'
            )

        elements.append(Paragraph(avail_line, avail_st))
        elements.append(Paragraph(contact_line, contact_st))
        elements.append(HRFlowable(width="100%", thickness=1.0, color=navy, spaceBefore=0, spaceAfter=5))

        # --- RÉSUMÉ ---
        elements.append(Paragraph(_markdown_to_reportlab(cv_data.get("tailoredSummary", "")), summary_st))

        # --- COMPÉTENCES TECHNIQUES ---
        elements.append(Paragraph("COMPÉTENCES TECHNIQUES" if is_fr else "TECHNICAL SKILLS", sec_st))
        elements.append(HRFlowable(width="100%", thickness=0.6, color=line_col, spaceBefore=0, spaceAfter=3))

        ai_items = [
            "PyTorch", "ONNX Runtime (INT8/FP32)", "TensorFlow Lite", "Hugging Face (WavLM)",
            "Computer Vision (MediaPipe, Grad-CAM XAI, ML Kit OCR)", "Scikit-learn",
            "RAG Pipelines", "LLM Orchestration", "Word2Vec / Gensim",
        ]
        lang_items = [
            "Python", "C#", "TypeScript", "SQL (PostgreSQL, SQLite)", "PHP", "Dart", "Bash", "Pandas", "NumPy",
        ]
        backend_items = [
            "FastAPI", ".NET Core", "Next.js 15 / React", "Docker", "MLflow", "DVC", "Evidently AI",
            "GCP (Firestore, Cloud Functions)", "Supabase", "Pytest", "Git", "CI/CD", "Linux/WSL2",
        ]

        hl_skills = [str(s).lower().strip() for s in (cv_data.get("highlighted_skills_order") or []) if str(s).strip()]

        def _reorder_items(items: List[str]) -> Tuple[List[str], int]:
            if not hl_skills:
                return items, 0
            matched, rest = [], []
            best_rank = 999
            for item in items:
                it_low = item.lower()
                rank = 999
                for idx_h, h in enumerate(hl_skills):
                    if h in it_low or it_low.split("(")[0].strip() in h:
                        rank = min(rank, idx_h)
                if rank < 999:
                    matched.append((rank, item))
                    best_rank = min(best_rank, rank)
                else:
                    rest.append(item)
            matched.sort(key=lambda x: x[0])
            score = (100 - best_rank) if best_rank < 999 else 0
            return [m[1] for m in matched] + rest, score

        ai_ordered, ai_score = _reorder_items(ai_items)
        lang_ordered, lang_score = _reorder_items(lang_items)
        backend_ordered, backend_score = _reorder_items(backend_items)

        if is_fr:
            skill_map = {
                "ai": f"<b>IA &amp; Machine Learning :</b> {', '.join(ai_ordered)}",
                "languages": f"<b>Langages &amp; Data :</b> {', '.join(lang_ordered)}",
                "backend": f"<b>Backend, Cloud &amp; DevOps :</b> {', '.join(backend_ordered)}",
            }
            lang_line = "<b>Langues :</b> Français (Langue maternelle), Anglais (Courant C1 - TOEIC 905/990 certifié)"
        else:
            skill_map = {
                "ai": f"<b>AI &amp; Machine Learning:</b> {', '.join(ai_ordered)}",
                "languages": f"<b>Languages &amp; Data:</b> {', '.join(lang_ordered)}",
                "backend": f"<b>Backend, Cloud &amp; DevOps:</b> {', '.join(backend_ordered)}",
            }
            lang_line = "<b>Languages:</b> English (Fluent C1 - Certified TOEIC 905/990), French (Native)"

        if hl_skills:
            bucket_scores = [("ai", ai_score), ("languages", lang_score), ("backend", backend_score)]
            bucket_scores.sort(key=lambda x: x[1], reverse=True)
            prio = [b[0] for b in bucket_scores]
        else:
            prio = cv_data.get("skillsPriority") or ["ai", "languages", "backend"]

        for bucket in prio:
            if bucket in skill_map:
                elements.append(Paragraph(skill_map[bucket], skill_st))
        for bucket in ("ai", "languages", "backend"):
            if bucket not in prio:
                elements.append(Paragraph(skill_map[bucket], skill_st))
        elements.append(Paragraph(lang_line, skill_st))

        # --- EXPÉRIENCE PROFESSIONNELLE ---
        elements.append(Paragraph("EXPÉRIENCE PROFESSIONNELLE" if is_fr else "PROFESSIONAL EXPERIENCE", sec_st))
        elements.append(HRFlowable(width="100%", thickness=0.6, color=line_col, spaceBefore=0, spaceAfter=3))
        if is_fr:
            elements.append(Paragraph("<b>Founder &amp; Lead Software Developer (Stage Entrepreneurial PÉPITE) — Étiquette Jaune</b> &nbsp;|&nbsp; Juin 2026 – Sept 2026", item_head_st))
            elements.append(Paragraph("Calais, France — Application mobile de vision par ordinateur et détection temps réel", item_sub_st))
            elements.append(Paragraph("• Conception de pipelines de Vision par Ordinateur embarqués (Google ML Kit OCR) pour l'extraction temps réel de prix et d'étiquettes sur mobile.", bullet_st))
            elements.append(Paragraph("• Architecture d'un backend serverless sur Google Cloud Firestore et Cloud Functions (TypeScript) avec intégration Stripe API et synchronisation temps réel.", bullet_st))
            elements.append(Paragraph("• <i>Technologies :</i> Flutter, Dart, Google ML Kit (OCR), Firebase, Cloud Functions (TypeScript), Stripe API, Git", bullet_st))
        else:
            elements.append(Paragraph("<b>Founder &amp; Lead Software Developer (Entrepreneurial Internship PÉPITE) — Étiquette Jaune</b> &nbsp;|&nbsp; Jun 2026 – Sep 2026", item_head_st))
            elements.append(Paragraph("Calais, France — On-Device Computer Vision &amp; Cloud Mobile Application", item_sub_st))
            elements.append(Paragraph("• Engineered on-device Computer Vision pipelines using Google ML Kit Text Recognition (OCR) for real-time product label and receipt extraction.", bullet_st))
            elements.append(Paragraph("• Architected a serverless backend on Google Cloud Firestore and Cloud Functions (TypeScript) with Stripe API integration and low-latency data synchronization.", bullet_st))
            elements.append(Paragraph("• <i>Technologies:</i> Flutter, Dart, Google ML Kit (OCR), Firebase, Cloud Functions (TypeScript), Stripe API, Git", bullet_st))

        # --- PROJETS TECHNIQUES SÉLECTIONNÉS ---
        elements.append(Paragraph("PROJETS D'INGÉNIERIE SÉLECTIONNÉS" if is_fr else "SELECTED TECHNICAL PROJECTS", sec_st))
        elements.append(HRFlowable(width="100%", thickness=0.6, color=line_col, spaceBefore=0, spaceAfter=3))

        for proj in cv_data.get("projects", [])[:3]:
            p_name = _markdown_to_reportlab(proj.get("name", ""))
            p_role = _markdown_to_reportlab(proj.get("role", ""))
            p_period = _markdown_to_reportlab(proj.get("period", "2026"))
            elements.append(Paragraph(f"<b>{p_name}</b> — <i>{p_role}</i> ({p_period})", item_head_st))
            for b in proj.get("bullets", []):
                elements.append(Paragraph(f"• {_markdown_to_reportlab(b)}", bullet_st))
            if proj.get("tech"):
                tech_lbl = "Technologies :" if is_fr else "Technologies:"
                elements.append(Paragraph(f"• <i>{tech_lbl}</i> {_markdown_to_reportlab(proj['tech'])}", bullet_st))

        # --- FORMATION & CERTIFICATIONS ---
        elements.append(Paragraph("FORMATION &amp; CERTIFICATIONS" if is_fr else "EDUCATION &amp; CERTIFICATIONS", sec_st))
        elements.append(HRFlowable(width="100%", thickness=0.6, color=line_col, spaceBefore=0, spaceAfter=3))
        if is_fr:
            elements.append(Paragraph("<b>Diplôme d'Ingénieur Informatique — Parcours Intelligence Artificielle (Bac+5 / MSc)</b> &nbsp;|&nbsp; 2024 – 2027", item_head_st))
            elements.append(Paragraph("EILCO (École d'Ingénieurs du Littoral Côte d'Opale), Calais — Modules : Deep Learning, Vision par Ordinateur, Machine Learning, MLOps, CI/CD.", skill_st))
            elements.append(Paragraph("<b>Classes Préparatoires aux Grandes Écoles (CPGE TSI)</b> &nbsp;|&nbsp; Lycée Antonin Artaud, Marseille &nbsp;|&nbsp; 2022 – 2024", item_head_st))
            elements.append(Paragraph("Formation intensive en Mathématiques approfondies, Physique appliquée, Sciences de l'Ingénieur et Algorithmique.", skill_st))
            elements.append(Paragraph("<b>Certification Anglais :</b> TOEIC Listening &amp; Reading — <b>905/990</b> (Niveau CECR C1 Courant)", skill_st))
        else:
            elements.append(Paragraph("<b>MSc / Engineering Degree in Computer Science — Artificial Intelligence Track</b> &nbsp;|&nbsp; 2024 – 2027", item_head_st))
            elements.append(Paragraph("EILCO (Graduate School of Engineering), France — Core coursework: Deep Learning, Computer Vision, Machine Learning, Software Architecture, MLOps, CI/CD.", skill_st))
            elements.append(Paragraph("<b>Intensive Engineering Preparatory Classes (CPGE TSI)</b> &nbsp;|&nbsp; Lycée Antonin Artaud, Marseille &nbsp;|&nbsp; 2022 – 2024", item_head_st))
            elements.append(Paragraph("Two-year intensive curriculum in Applied Mathematics, Physics, Control Engineering, and Algorithms.", skill_st))
            elements.append(Paragraph("<b>English Certification:</b> TOEIC Listening &amp; Reading — <b>905/990</b> (CEFR C1 Fluent)", skill_st))

        # --- CENTRES D'INTÉRÊT ---
        elements.append(Paragraph("ENGAGEMENT &amp; CENTRES D'INTÉRÊT" if is_fr else "INTERESTS &amp; COMMUNITY", sec_st))
        elements.append(HRFlowable(width="100%", thickness=0.6, color=line_col, spaceBefore=0, spaceAfter=3))
        if is_fr:
            elements.append(Paragraph("• <b>Modding &amp; Théorie des Jeux :</b> Modding de jeux vidéo (scripting, structures de données) et tournois compétitifs de jeux de cartes stratégiques.", bullet_st))
            elements.append(Paragraph("• <b>Engagement Associatif &amp; Secourisme :</b> Bénévole associatif et titulaire du certificat de secourisme PSC1.", bullet_st))
        else:
            elements.append(Paragraph("• <b>Game Modding &amp; Decision Theory:</b> Video game modding (gameplay scripting, data structures) and competitive strategy card games.", bullet_st))
            elements.append(Paragraph("• <b>Community Volunteering &amp; First Aid:</b> Active non-profit volunteer and certified in First Aid (PSC1 / Emergency Response).", bullet_st))

        doc.build(elements)
        return output_path

    # =========================================================================
    # GÉNÉRATION DE LETTRE DE MOTIVATION SANS MARKDOWN BRUT
    # =========================================================================

    def generate_cover_letter(
        self,
        job_description: str,
        job_title: str,
        company: str,
        language: str = "en",
    ) -> str:
        """
        Génère une lettre de motivation percutante, technique et pragmatique
        adaptée aux spécifications du poste via Gemini, en texte pur (0 Markdown brut).
        """
        lang_code = "fr" if language == "fr" else "en"
        if not self.api_key:
            print("⚠️ [Gemini] Clé API absente, utilisation du gabarit de secours.")
            return self._fallback_letter(job_title, company, lang_code)

        lang_instruction = (
            "Rédige la lettre en Français standard soigné."
            if lang_code == "fr"
            else "Write the ENTIRE cover letter in professional engineering English (zero French words)."
        )

        system_instruction = f"""Tu es un assistant expert en rédaction technique pour ingénieurs d'élite.
Ton objectif : Rédiger une lettre de motivation percutante, BRUTE, PRAGMATIQUE et HAUTEMENT TECHNIQUE pour Badroudine Bacar.

PROFIL DU CANDIDAT :
- Nom : {self.candidate_name}
- Formation : Élève-ingénieur en dernière année (Bac+5 / MSc) à {self.candidate_school}, spécialité Intelligence Artificielle & Data Science. Issu de CPGE TSI.
- Compétences phares vérifiées :
  * PyTorch, Hugging Face, Computer Vision (OpenCV, Google ML Kit OCR), RAG Pipelines & LLM Orchestration (Gemini API, Pydantic v2)
  * FastAPI, Docker, PostgreSQL, C# (.NET Core), TypeScript, Next.js
  * Expérience PÉPITE chez Étiquette Jaune (Jun–Sep 2026) : vision embarquée OCR + backend serverless GCP
- Statut : Citoyen de l'Union Européenne (aucun visa requis en UE) — TOEIC 905/990 (Niveau C1)
- Disponibilité : Stage de Fin d'Études (6 mois) dès Mars 2027.

CONSIGNES STRICTES DE RÉDACTION :
1. FORMATAGE STRICT : N'UTILISE AUCUNE SYNTAXE MARKDOWN (**gras**, *italique*, # titres, `code`). Écris uniquement en texte brut propre.
2. TON : Zéro bavardage, zéro flagornerie ("votre prestigieuse entreprise"), zéro formule creuse. Sois direct, concret, orienté résultats d'ingénierie.
3. STRUCTURE (Court et compact, 3 à 4 paragraphes) :
   - Objet : précis sur le poste et l'entreprise.
   - Paragraphe 1 : Accroche directe sur le poste et adéquation immédiate avec la stack technique de l'offre.
   - Paragraphe 2 : Réalisation technique concrète (PhaseGuard multimodal PyTorch/ONNX INT8 EER 6.37% / AUC 0.9842, Pipeline MLOps DVC/MLflow/Evidently AI, Antigravity RAG/LLM, VectorWord FastAPI/Docker, ou Étiquette Jaune OCR) en lien direct avec la fiche de poste.
   - Paragraphe 3 : Disponibilité Mars 2027 pour 6 mois, statut Citoyen UE (sans visa), et appel à l'échange technique.
4. {lang_instruction}
5. NE METS PAS d'en-tête avec adresses fictives."""

        user_prompt = f"""OFFRE D'EMPLOI CIBLE :
Entreprise : {company}
Intitulé du poste : {job_title}
Description complète :
{job_description[:3000]}

Génère la lettre de motivation technique sur-mesure en texte brut sans astérisques Markdown."""

        letter_text = self._call_gemini(f"{system_instruction}\n\n{user_prompt}", json_mode=False, temperature=0.3)
        if letter_text:
            return letter_text.replace("**", "").strip()

        return self._fallback_letter(job_title, company, lang_code)

    def _fallback_letter(self, job_title: str, company: str, language: str) -> str:
        """Gabarit technique de secours en cas d'indisponibilité momentanée du LLM."""
        if language != "fr":
            return f"""Subject: Application for {job_title} – Badroudine Bacar

Dear Hiring Team at {company},

Currently completing my MSc in Engineering (Artificial Intelligence & Software Engineering) at EILCO (France) following intensive preparatory classes (CPGE TSI), I am applying for the {job_title} position at {company}. As an EU Citizen fluent in English (TOEIC 905/990, CEFR C1), I require no visa sponsorship and am available starting March 2027 for a 6-month end-of-studies internship.

My engineering background centers on building production-grade AI and backend systems:
- Designed Antigravity, an automated LLM & RAG pipeline utilizing Gemini API, strict Pydantic v2 validation, and Docker.
- Architected VectorWord, a low-latency (< 40ms) FastAPI semantic search engine powered by multilingual Word2Vec embeddings and deployed with Docker and TypeScript/Next.js.
- Engineered on-device Computer Vision (OCR) pipelines and serverless GCP backends during my entrepreneurial internship at Étiquette Jaune.

I would welcome the opportunity to discuss how my practical experience in machine learning, computer vision, and backend deployment aligns with {company}'s engineering roadmap.

Best regards,
{self.candidate_name}
{self.candidate_phone} • {self.candidate_email}"""
        else:
            return f"""Objet : Candidature au poste de {job_title} – Badroudine Bacar

Madame, Monsieur,

Actuellement en dernière année de cycle ingénieur (Bac+5) à l'EILCO, spécialité Intelligence Artificielle et Informatique, je vous adresse ma candidature pour le poste de {job_title} au sein de {company}. Disponible dès mars 2027 pour un stage de fin d'études (PFE) de 6 mois, je dispose du niveau C1 en anglais (TOEIC 905/990).

Mon socle technique s'articule autour de systèmes d'IA et d'ingénierie logicielle déployés en conditions réelles :
- Conception du pipeline Antigravity (LLM & RAG) sous API Gemini, validation Pydantic v2 et Docker.
- Architecture de VectorWord, un moteur de similarité sémantique sous FastAPI et Word2Vec (< 40ms de latence) conteneurisé avec Docker.
- Développement de pipelines de Vision par Ordinateur embarqués (OCR) et backend serverless GCP lors de mon stage PÉPITE chez Étiquette Jaune.

Je serais ravi d'échanger techniquement avec votre équipe sur vos défis actuels.

Cordialement,
{self.candidate_name}
{self.candidate_phone} • {self.candidate_email}"""

    def export_pdf(
        self,
        letter_text: str,
        job_title: str,
        company: str,
        output_dir: Optional[str] = None,
        language: str = "en",
    ) -> str:
        """
        Compile le texte de la lettre en un fichier PDF épuré, sans astérisques Markdown,
        dans la langue adaptée à l'offre via ReportLab.
        """
        output_dir = output_dir or str(
            Path(__file__).resolve().parent.parent.parent / "output"
        )
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        clean_comp = re.sub(r"[^a-zA-Z0-9_-]", "_", company)[:20]
        pdf_filename = f"Lettre_Motivation_{clean_comp}.pdf"
        pdf_path = os.path.join(output_dir, pdf_filename)

        if not HAS_REPORTLAB:
            txt_path = pdf_path.replace(".pdf", ".txt")
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(letter_text)
            return txt_path

        doc = SimpleDocTemplate(
            pdf_path,
            pagesize=A4,
            rightMargin=50,
            leftMargin=50,
            topMargin=48,
            bottomMargin=48,
        )

        styles = getSampleStyleSheet()
        normal_style = styles["Normal"]

        body_style = ParagraphStyle(
            "LetterBody",
            parent=normal_style,
            fontName="Helvetica",
            fontSize=10.2,
            leading=14.8,
            textColor=colors.HexColor("#18181b"),
            spaceAfter=11,
        )

        header_name_style = ParagraphStyle(
            "LetterHeaderName",
            parent=normal_style,
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=18,
            textColor=colors.HexColor("#1E3A8A"),
            spaceAfter=3,
        )

        header_sub_style = ParagraphStyle(
            "LetterHeaderSub",
            parent=normal_style,
            fontName="Helvetica",
            fontSize=9.2,
            leading=13,
            textColor=colors.HexColor("#475569"),
            spaceAfter=16,
        )

        elements = []
        elements.append(Paragraph(self.candidate_name, header_name_style))

        sub_txt = (
            f"Élève-Ingénieur IA (Bac+5) • EILCO | {self.candidate_phone} • {self.candidate_email}"
            if language == "fr"
            else f"AI &amp; ML MSc Engineering Student (EILCO) • EU Citizen | {self.candidate_phone} • {self.candidate_email}"
        )
        elements.append(Paragraph(sub_txt, header_sub_style))
        elements.append(HRFlowable(width="100%", thickness=0.8, color=colors.HexColor("#CBD5E1"), spaceBefore=0, spaceAfter=14))

        paragraphs = [p.strip() for p in letter_text.split("\n\n") if p.strip()]
        for p in paragraphs:
            formatted_p = _markdown_to_reportlab(p).replace("\n", "<br/>")
            elements.append(Paragraph(formatted_p, body_style))

        doc.build(elements)
        print(f"📄 [PDF] Lettre de motivation générée ({language.upper()}) : {pdf_path}")
        return pdf_path

    # =========================================================================
    # FALLBACK Q&A FORMULAIRES (CHAMPS IMPRÉVUS) + MESSAGE D'APPROCHE HUMAIN
    # =========================================================================

    def answer_form_question(
        self,
        question_text: str,
        job_title: str,
        company: str,
        field_type: str = "text",
    ) -> Optional[str]:
        """
        Résout dynamiquement une question imprévue d'un formulaire Easy Apply / ATS
        à partir du Ground Truth vérifié de Badroudine (appelé uniquement en dernier recours).
        """
        q = (question_text or "").strip()
        if not q or len(q) < 4 or not self.api_key:
            return None

        numeric_rule = (
            "Output ONLY a single integer or short number (e.g. 2 or 1500), nothing else."
            if field_type == "number"
            else "If the question asks for a numeric value (salary, stipend, amount, years, months, hours, age, GPA), output ONLY digits (e.g. '1500' or '6' or '2'). Otherwise output ONLY a crisp, direct answer (1-2 short factual sentences max, or a short value like 'March 2027'). No bullet points, no markdown, no em-dashes."
        )

        prompt = f"""You are filling a job application form field on behalf of Badroudine Bacar.
GROUND TRUTH (DO NOT INVENT FACTS):
- Final-year MSc Computer Science & AI engineering student (ING3) at EILCO, Calais, France (graduating 2027), CPGE TSI background.
- French / EU Citizen (full right to work in EU/EEA/Switzerland without visa sponsorship).
- Available full-time starting March 2027 for a 6-month end-of-studies internship (PFE / Master's thesis).
- Languages: French (Native), English (C1, TOEIC 905/990). German/Dutch: None.
- Stack: Python, C#, TypeScript, SQL, PHP, PyTorch, TensorFlow Lite, Hugging Face, RAG/LLM, OpenCV, ML Kit OCR, FastAPI, .NET Core, Angular, Docker, GCP, Supabase, Git.
- Experience: Founder & Lead Developer at Etiquette Jaune (Jun-Sep 2026, mobile OCR + Firebase/TypeScript), Antigravity (LLM/RAG pipeline with Gemini + Pydantic), VectorWord (FastAPI Word2Vec semantic search), EILCO PIC (SQL/PostgreSQL), Draw1 (C# .NET Core + Angular).
- Notice period: None / available March 2027. Expected internship stipend: 1500 EUR/month (flexible).

TARGET JOB: {job_title} at {company}
FORM QUESTION: "{q}"

{numeric_rule}"""

        ans = self._call_gemini(prompt, json_mode=False, temperature=0.15)
        if not ans:
            return None
        ans = ans.strip().strip('"').strip("'").replace("—", "-").replace("**", "")
        if field_type == "number":
            m = re.search(r"\d+(?:[.,]\d+)?", ans)
            return m.group(0) if m else "2"
        return ans[:380]

    def generate_short_outreach(
        self,
        company: str,
        job_title: str,
        recruiter_name: str,
        job_description: str,
        language: str = "en",
    ) -> str:
        """
        Génère un message d'approche humain court (3-4 lignes, sans puces ni gras ni tiret cadratin)
        UNIQUEMENT lorsqu'un contact recruteur réel (email ou profil LinkedIn) a été extrait.
        """
        first_name = (recruiter_name or "").strip().split()[0] if recruiter_name else ""
        is_fr = language == "fr"

        if not self.api_key:
            if is_fr:
                greet = f"Bonjour {first_name}," if first_name else "Bonjour,"
                return (
                    f"{greet}\n\n"
                    f"Je viens de postuler au stage {job_title} chez {company} pour mars 2027 (6 mois, dernière année EILCO parcours IA). "
                    f"Mes projets en Python, LLM/RAG et développement full stack collent directement à ce que vous recherchez. "
                    f"Je serais ravi d'en discuter quelques minutes si mon profil correspond à vos besoins.\n\n"
                    f"Bien cordialement,\nBadroudine Bacar"
                )
            greet = f"Hi {first_name}," if first_name else "Hello,"
            return (
                f"{greet}\n\n"
                f"I just applied for the {job_title} role at {company} for a 6-month internship starting March 2027 (final-year AI engineering student at EILCO, EU citizen). "
                f"My work on LLM/RAG pipelines, Computer Vision, and FastAPI/.NET backends aligns directly with your team's stack. "
                f"I would be glad to connect briefly if my background fits what you are looking for.\n\n"
                f"Best regards,\nBadroudine Bacar"
            )

        lang_rule = "Write in natural, human FRENCH." if is_fr else "Write in natural, human ENGLISH."
        greeting_hint = (
            f"Start with 'Bonjour {first_name},'" if (is_fr and first_name)
            else ("Start with 'Bonjour,'" if is_fr else (f"Start with 'Hi {first_name},'" if first_name else "Start with 'Hello,'"))
        )
        signoff_hint = "End with 'Bien cordialement,\\nBadroudine Bacar'." if is_fr else "End with 'Best regards,\\nBadroudine Bacar'."

        prompt = f"""Write a short, genuinely motivated direct outreach message (90 to 125 words, 2-3 short paragraphs) from Badroudine Bacar to {recruiter_name or 'the hiring team'} specifically for the "{job_title}" internship at "{company}".

MANDATORY CONTENT RULES:
1. {greeting_hint}
2. In the VERY FIRST SENTENCE, explicitly mention BOTH the exact role title ("{job_title}") AND the exact company name ("{company}"). NEVER open with "Hi, I am Badroudine Bacar...".
3. Explain WHY this specific role at {company} caught your attention by referencing 1 or 2 concrete technical missions, products, or tools actually described in the job excerpt below.
4. Connect those exact missions to 1 or 2 verified projects you actually built (pick ONLY what genuinely fits):
   - Etiquette Jaune (on-device OCR Computer Vision + TypeScript/Firebase serverless backend)
   - Antigravity (autonomous LLM/RAG pipeline using Gemini API, strict JSON validation, and local LLM orchestration)
   - MLOps Churn Pipeline (reproducible Scikit-learn training with MLflow, DVC, Evidently AI drift monitoring, FastAPI/Docker, Pytest CI/CD)
   - VectorWord (FastAPI semantic search backend with Word2Vec embeddings, Docker, Next.js/TypeScript, Supabase)
   - EILCO PIC (relational SQL/PostgreSQL schema and Python/Pandas backend automation)
   - Draw1 (C# .NET Core / Entity Framework REST API with Swagger and Angular frontend)
5. Briefly state practical fit: final-year AI & Computer Engineering student at EILCO, EU citizen (no visa needed), available March 2027 for 6 months.
6. {signoff_hint}

STRICT STYLE RULES:
- {lang_rule}
- NO bullet points, NO bold text, NO markdown, NO em-dashes ("—").
- FORBIDDEN generic phrases: "passionate", "synergy", "cutting-edge", "thrilled", "would love to contribute", "your current needs", "scale your infrastructure", "your operations team".
- Write like a real motivated engineering student talking peer-to-peer to an engineer or recruiter.

JOB EXCERPT ({company} — {job_title}):
{job_description[:2200]}"""

        raw = self._call_gemini(prompt, json_mode=False, temperature=0.35)
        if not raw:
            return ""
        cleaned = raw.strip().replace("—", ",").replace("**", "").replace("•", "").replace("- ", "")
        # Garde-fou : s'assurer que le nom exact de l'entreprise est bien mentionné
        if company and company.lower() not in cleaned.lower():
            prefix = (
                f"Concernant le poste {job_title} chez {company} :\n\n"
                if is_fr
                else f"Regarding the {job_title} internship at {company}:\n\n"
            )
            cleaned = prefix + cleaned
        return cleaned[:950]

    def resolve_form_choices(
        self,
        questions: List[Dict[str, Any]],
        job_title: str,
        company: str,
    ) -> Dict[str, Any]:
        """
        Option 2 + Option 3 : Résout en UN SEUL appel Gemini JSON tous les groupes radio
        et checkboxes d'un écran Easy Apply à partir du Ground Truth vérifié.
        Renvoie 'UNSURE' (radio) ou ['UNSURE'] (checkbox) en cas d'ambiguïté pour déclencher le garde-fou.
        """
        if not questions or not self.api_key:
            return {}

        prompt = f"""You are filling radio buttons and checkboxes on a LinkedIn Easy Apply form for Badroudine Bacar.
NEVER guess blindly. Read every question and ONLY select from the exact provided `options`.

CANDIDATE VERIFIED GROUND TRUTH:
- Full Name: Badroudine Bacar
- Education: Final-year MSc / Engineering student (ING3, Bac+5) in Computer Science & AI at EILCO (2024-2027), CPGE TSI (2022-2024). Currently enrolled student (NOT yet graduated).
- Citizenship & Work Auth: French / EU citizen. Full legal right to work across EU/EEA/Switzerland. Does NOT require visa sponsorship ("No" to sponsorship questions, "Yes" to legally authorized to work in EU/EEA).
- Availability: Full-time starting March 2027 for 6 months (end-of-studies internship / PFE). Open to relocation & onsite/hybrid work in Europe.
- Languages: French (Native/Bilingual), English (Fluent C1, TOEIC 905/990). German, Dutch, Spanish, Italian, Finnish, Polish: NONE / No fluency (answer "No" or do NOT check them).
- Technical Stack: Python, C#, TypeScript, JavaScript, SQL (PostgreSQL, SQLite), PHP, Dart, Flutter, Bash, PyTorch, TensorFlow Lite, Hugging Face, OpenCV, ML Kit OCR, RAG, LLM, FastAPI, .NET Core, Angular, Next.js, Docker, GCP, Firebase, Supabase, Git, CI/CD, Linux.
- Experience: ~1 year of real engineering/internship/project experience (Founder & Lead Dev internship Jun-Sep 2026 + AI/Full-Stack projects). Answer "No" to questions requiring 3+ or 5+ years of senior professional experience.
- Legal/Background: No criminal record, not a government official, no relatives at company, no disability (or prefer not to say).

TARGET ROLE: {job_title} at {company}

QUESTIONS ON THIS FORM STEP (JSON):
{json.dumps(questions, ensure_ascii=False, indent=2)}

STRICT OUTPUT RULES:
- Return a strictly valid JSON object mapping each question `id` to your decision:
  - For type "radio": value MUST be ONE exact string copied verbatim from that question's `options`, OR `"UNSURE"` if ambiguous/sensitive/no honest option fits.
  - For type "checkbox": value MUST be a JSON array of exact option strings to CHECK (e.g. `["English", "French"]`), or `[]` to leave unchecked, or `["UNSURE"]` if ambiguous. Always check standard Privacy Policy / Terms / GDPR / Consent / Acknowledge checkboxes. NEVER check languages or skills Badroudine does not have.
- Output ONLY the JSON object, nothing else."""

        raw = self._call_gemini(prompt, json_mode=True, temperature=0.1)
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
