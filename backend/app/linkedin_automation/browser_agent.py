"""
browser_agent.py — Module Playwright pour LinkedIn Easy Apply (Étapes 1, 2 et 4).

Fonctionnalités :
1. Gestion de session & Anti-Bot : Profil persistant (user_data_dir), injection de cookies.json,
   mouvements de souris humains, défilement aléatoire et cadence de frappe naturelle.
2. Scraping du Sourcing : Recherche d'offres ciblées (Machine Learning, PyTorch, Stage)
   filtrées strictement sur 'f_AL=true' (Candidature simplifiée).
3. Soumission du formulaire : Remplissage automatique des champs (Téléphone, Expérience, Visas),
   upload du CV/Lettre PDF généré, capture de validation et soumission.
"""

import os
import re
import sys
import json
import time
import math
import random
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

# Encodage console Windows pour éviter UnicodeEncodeError avec les emojis
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

from playwright.sync_api import sync_playwright, Page, BrowserContext, ElementHandle, TimeoutError as PlaywrightTimeoutError

def is_france_location(loc_str: str) -> bool:
    """
    Vérifie si la localisation est située en France ou hors zone UE/Suisse autorisée
    (ex: Bali, Indonésie, USA). Pour les élèves de l'EILCO, le stage PFE doit être
    en Europe hors France (Suisse, Luxembourg, Belgique, Allemagne, Pays-Bas, Suède, Irlande...).
    """
    if not loc_str:
        return False
    s = loc_str.lower().strip()
    import re

    # Exclusion absolue des destinations hors Europe / pièges
    non_europe = [
        "bali", "indonesia", "indonésie", "indonesie", "india", "inde",
        "united states", "usa", "canada", "australia", "dubai", "singapore",
    ]
    if any(re.search(r'\b' + re.escape(ne) + r'\b', s) for ne in non_europe):
        return True

    # Exceptions pays européens & grandes villes hors-France autorisés
    eu_allowed = [
        "suisse", "switzerland", "schweiz", "genève", "geneve", "geneva", "lausanne", "zurich", "zürich",
        "bâle", "basel", "berne", "bern", "vaud", "neuchâtel", "neuchatel", "fribourg", "valais",
        "luxembourg", "esch-sur-alzette", "belval", "kirchberg", "bertrange", "mamer", "windhof", "betzdorf", "strassen",
        "belgique", "belgium", "bruxelles", "brussels", "liège", "liege", "namur", "louvain", "leuven",
        "charleroi", "mons", "wavre", "nivelles", "anvers", "antwerp", "gand", "ghent",
        "germany", "allemagne", "berlin", "munich", "münchen", "hamburg", "frankfurt", "stuttgart", "cologne", "köln",
        "netherlands", "pays-bas", "holland", "amsterdam", "rotterdam", "utrecht", "eindhoven", "delft",
        "sweden", "suède", "stockholm", "gothenburg", "denmark", "danemark", "copenhagen",
        "ireland", "irlande", "dublin", "austria", "autriche", "vienna", "wien",
        "norway", "norvège", "oslo", "finland", "finlande", "helsinki", "espoo", "uusimaa",
        "poland", "pologne", "warsaw", "krakow", "spain", "espagne", "madrid", "barcelona", "barcelone",
        "italy", "italie", "milan", "rome", "turin", "greece", "grèce", "athènes", "athens",
        "united kingdom", "london", "londres", "cambridge", "oxford", "edinburgh",
        "portugal", "lisbon", "lisbonne", "porto", "czech", "prague", "estonia", "tallinn", "monaco",
    ]
    if any(k in s for k in eu_allowed):
        return False

    france_indicators = [
        "france", "paris", "poissy", "lyon", "toulouse", "bordeaux", "nantes",
        "lille", "marseille", "rennes", "strasbourg", "montpellier",
        "nice, france", "nice (france)", "nice, provence", "nice, alpes-maritimes",
        "grenoble", "sophia antipolis", "brest", "rouen", "reims", "clermont-ferrand",
        "île-de-france", "ile-de-france", "hauts-de-france", "auvergne", "rhône-alpes", "rhone-alpes",
        "occitanie", "nouvelle-aquitaine", "grand est", "pays de la loire", "bretagne",
        "normandie", "normandy", "bourgogne", "centre-val de loire", "corse", "calais", "dunkerque",
        "caligny", "flers", "caen", "le havre", "station f", "station-f",
        "edf", "cnrs", "inria", "cea saclay", "cea grenoble",
        # Villes françaises & banlieues tech fréquentes sans mention ", France" sur LinkedIn FR
        "châtillon", "chatillon", "le plessis-robinson", "plessis-robinson", "bourges",
        "aix-en-provence", "olivet", "nancy", "orléans", "orleans", "metz", "dijon",
        "angers", "tours", "limoges", "amiens", "besançon", "besancon", "perpignan",
        "mulhouse", "pau", "annecy", "chambéry", "chambery", "valence", "avignon",
        "toulon", "cannes", "antibes", "valbonne", "biot", "mérignac", "merignac",
        "pessac", "blagnac", "labège", "labege", "colomiers", "vélizy", "velizy",
        "massy", "saclay", "palaiseau", "orsay", "boulogne-billancourt", "issy-les-moulineaux",
        "neuilly-sur-seine", "levallois", "courbevoie", "la défense", "la defense",
        "puteaux", "nanterre", "clichy", "saint-ouen", "montrouge", "malakoff", "bagneux",
        "antony", "clamart", "meudon", "sèvres", "sevres", "suresnes", "rueil-malmaison",
        "colombes", "asnières", "asnieres", "gennevilliers", "saint-denis", "aubervilliers",
        "pantin", "vincennes", "montreuil", "ivry-sur-seine", "vitry-sur-seine",
        "créteil", "creteil", "noisy-le-grand", "marne-la-vallée", "cergy", "guyancourt",
        "montigny-le-bretonneux", "trappes", "versailles", "saint-quentin-en-yvelines",
        "évry", "evry", "les ulis", "villejuif", "gentilly", "arcueil", "fontenay-aux-roses",
        "villeneuve-d'ascq", "roubaix", "tourcoing", "villeurbanne", "vénissieux", "venissieux",
        "meylan", "montbonnot", "cestas", "cesson-sévigné", "cesson-sevigne", "bruz",
        "saint-herblain", "carquefou", "illkirch", "schiltigheim", "vandœuvre", "vandoeuvre",
        "niort", "poitiers", "la rochelle", "le mans", "lannion", "vannes", "lorient",
        "quimper", "cherbourg", "troyes", "belfort", "sochaux", "béziers", "beziers",
        "nîmes", "nimes", "bayonne", "tarbes", "albi", "castres", "saint-malo", "saint-nazaire",
        "cedex", "provence-alpes-côte d'azur",
    ]
    for ind in france_indicators:
        if re.search(r'\b' + re.escape(ind) + r'\b', s):
            return True
    return False


def is_allowed_francophone_abroad(text: str) -> bool:
    """
    Vérifie si une offre rédigée en français mentionne explicitement un pays/ville francophone HORS France
    (Suisse, Luxembourg, Belgique, Monaco). Toute autre offre en français sans cette mention est en France !
    """
    if not text:
        return False
    s = text.lower()
    allowed_fr_abroad = (
        "suisse", "switzerland", "schweiz", "genève", "geneve", "geneva", "lausanne", "vaud",
        "neuchâtel", "neuchatel", "fribourg", "valais", "zurich", "zürich", "bâle", "basel", "berne", "bern", "romand",
        "luxembourg", "esch-sur-alzette", "belval", "kirchberg", "bertrange", "mamer", "windhof", "betzdorf", "strassen",
        "belgique", "belgium", "bruxelles", "brussels", "liège", "liege", "namur", "louvain", "leuven",
        "charleroi", "mons", "wavre", "nivelles", "anvers", "antwerp", "gand", "ghent", "wallonie", "flandre",
        "monaco",
    )
    return any(re.search(r'\b' + re.escape(k) + r'\b', s) for k in allowed_fr_abroad)


def detect_offer_language(title: str = "", desc: str = "") -> str:
    """
    Détecte avec précision la langue de rédaction de l'offre (0 token / ultra-rapide).
    Retourne 'en', 'fr', 'de', 'nl', 'it', 'es', 'da', 'no', 'sv', 'cs', ou 'pl'.
    """
    import re
    title_l = (title or "").lower()
    combined = f"{title} {desc[:2000]}".lower()

    # 1. Calcul des scores sur le texte complet AVANT tout raccourci sur le titre
    # (évite de rejeter une offre 100% EN dont le titre contient 'Praktikum / Intern' ou 'Werkstudent')
    def count_words(words):
        return sum(1 for w in words if re.search(r'\b' + re.escape(w) + r'\b', combined))

    scores = {
        "de": count_words(["und", "oder", "für", "mit", "ihre aufgaben", "wir suchen", "deine aufgaben", "praktikum", "werkstudent", "anforderungen", "kenntnisse", "bewerbung"]),
        "nl": count_words(["wij zoeken", "jouw profiel", "functieomschrijving", "stagiair", "afstudeerstage", "afstudeeropdracht", "meeloopstage", "stageplaats", "nederlands", "opleiding", "ervaring met", "het", "voor", "digitale"]),
        "it": count_words(["tirocinio", "ricerca", "siamo", "requisiti", "competenze", "sviluppo", "conoscenza", "lavoro", "presenza", "aziendale", "offerta", "italiano"]),
        "es": count_words(["prácticas", "practicas", "beca", "buscamos", "requisitos", "funciones", "conocimientos", "experiencia", "español", "empresa", "estudiante", "ingeniería", "ingenieria", "datos", "inteligencia artificial"]),
        "fi": count_words(["etsimme", "harjoittelija", "työtehtävät", "vaatimukset", "suomi", "osaaminen", "kokemus", "työpaikka"]),
        "da": count_words(["vi søger", "arbejdsopgaver", "kvalifikationer", "studentermedhjælper", "dansk", "studerende", "erfaring"]),
        "no": count_words(["vi søker", "sommerprosjekt", "arbeidsoppgaver", "kvalifikasjoner", "norsk", "erfaring"]),
        "sv": count_words(["vi söker", "arbetsuppgifter", "kvalifikationer", "svenska", "erfarenhet"]),
        "pl": count_words(["poszukujemy", "wymagania", "obowiązki", "oferujemy", "praktyki", "staż", "polski"]),
        "cs": count_words(["hledáme", "požadavky", "nabízíme", "diplomové", "stáže", "praxe"]),
        "fr": count_words(["vos missions", "profil recherché", "stage", "stagiaire", "école d'ingénieurs", "compétences", "développement", "notre équipe", "conception", "apprentissage"]),
        "en": count_words(["the", "and", "with", "for", "internship", "intern", "responsibilities", "qualifications", "requirements", "skills", "experience", "about the role", "what you'll do"]),
    }

    en_score = scores["en"]
    fr_score = scores["fr"]
    has_rich_desc = len((desc or "").strip()) >= 120

    # Si la description existe et est clairement rédigée en anglais (ou français), ne pas rejeter à cause d'un mot-clé bilingue dans le titre
    max_other = max(scores[l] for l in ("de", "nl", "it", "es", "fi", "da", "no", "sv", "pl", "cs"))
    if has_rich_desc and en_score >= 4 and max_other <= 2:
        return "en"
    if has_rich_desc and fr_score >= 4 and max_other <= 2:
        return "fr"

    # 2. Signaux explicites dans le titre (uniquement si la description n'est pas clairement EN/FR)
    if re.search(r"\b(tirocinio|stage curriculare|ricerca|sviluppatore)\b", title_l):
        return "it"
    if re.search(r"\b(prácticas|practicas|beca|becario)\b", title_l):
        return "es"
    if re.search(r"\b(praktikum|praktikant|werkstudent|abschlussarbeit|duales|ausbildung|fachinformatiker)\b", title_l):
        return "de"
    if re.search(r"\b(meeloopstage|afstudeerstage|afstudeeropdracht|stagiair|hbo stage|stageplaats)\b", title_l):
        return "nl"
    if re.search(r"\b(studentermedhjælper|sommerjob|praktikplads)\b", title_l):
        return "da"
    if re.search(r"\b(sommerprosjekt|sommerjobb)\b", title_l):
        return "no"
    if re.search(r"\b(diplomové|bakalářské|stáže|praxe)\b", title_l):
        return "cs"
    if re.search(r"\b(praktyki|staż|staz)\b", title_l):
        return "pl"

    # 3. Si une langue non-FR/non-EN obtient un score clair (>= 3) devant EN et FR
    for lang in ("de", "nl", "it", "es", "fi", "da", "no", "sv", "pl", "cs"):
        if scores[lang] >= 3 and scores[lang] >= en_score * 0.6 and scores[lang] >= fr_score:
            return lang

    if fr_score > en_score and fr_score >= 3:
        return "fr"
    return "en"


def requires_non_en_fr(text: str = "") -> bool:
    """
    Vérifie phrase par phrase si l'offre EXIGE réellement une langue non maîtrisée (DE/NL/ES/IT/etc.).
    Ignore les faux positifs : 'German-speaking markets/clients', 'German is a plus/bonus/optional/not required',
    ou 'German or English' (alternative autorisant l'anglais).
    """
    t = (text or "").lower()
    if not t:
        return False

    non_en_fr_langs = r"(?:german|dutch|spanish|finnish|polish|italian|swedish|danish|norwegian)"
    strict_patterns = [
        rf"\b(?:fluent|native|business\s+fluent|proficient|c1|c2|mother\s+tongue)\s+(?:in\s+)?{non_en_fr_langs}\b",
        rf"\b{non_en_fr_langs}\s+(?:is\s+required|is\s+mandatory|required|mandatory|fluency\s+required|c1|c2|native)\b",
        rf"\b(?:fluency|proficiency)\s+in\s+{non_en_fr_langs}\b",
        r"\bsehr gute deutschkenntnisse\b",
        r"\bfließend(?:es)? deutsch\b",
        r"\bdeutschkenntnisse\s+(?:erforderlich|vorausgesetzt|zwingend)\b",
        r"\bnederlands\s+(?:vereist|verplicht)\b",
        r"\bvloeiend\s+nederlands\b",
        r"\bsuomen\s+kielen\s+taito\b",
    ]

    optional_or_context_exemptions = [
        r"\bor\s+english\b",
        r"\band/or\s+english\b",
        r"\benglish\s+or\b",
        r"\bis\s+a\s+plus\b",
        r"\ba\s+plus\b",
        r"\bbonus\b",
        r"\bnice[\s-]to[\s-]have\b",
        r"\badvantage\b",
        r"\bbeneficial\b",
        r"\boptional\b",
        r"\bnot\s+required\b",
        r"\bnot\s+mandatory\b",
        r"\bno\s+\w+\s+required\b",
        r"\bpreferred\s+but\s+not\b",
        r"\bwelcome\s+but\s+not\b",
        r"\bworking\s+language\s+is\s+english\b",
        r"\bmarkets?\b",
        r"\bclients?\b",
        r"\bcustomers?\b",
        r"\bcountries\b",
        r"\bregion\b",
        r"\bdach\b",
    ]

    sentences = re.split(r"[\n\r.;!?•]+", t)
    for sent in sentences:
        s = sent.strip()
        if not s:
            continue
        if any(re.search(p, s) for p in strict_patterns):
            if any(re.search(ex, s) for ex in optional_or_context_exemptions):
                continue
            return True
    return False


def is_paid_placement_agency(title: str = "", desc: str = "") -> Tuple[bool, str]:
    """Détecte les agences de placement payantes / talent brokers facturant des frais aux étudiants."""
    combined = f"{title} {desc}".lower()
    agency_patterns = [
        (r"\bplacement\s+support\s+programm?e\b", "Agence de placement payante (placement support programme)"),
        (r"\bbasic\s+package\b", "Agence à forfait payant (Basic Package)"),
        (r"\ball[\s-]inclusive\s+package\b", "Agence à forfait payant (All-Inclusive Package)"),
        (r"\bbali\s+interns\b|\binternships\s+in\s+bali\b", "Agence de placement Bali"),
        (r"\b(?:program|placement|tuition|agency)\s+fee(?:s)?\b", "Frais d'agence facturés au candidat"),
    ]
    for pat, label in agency_patterns:
        if re.search(pat, combined):
            return True, label
    return False, ""


def is_internship_or_thesis(title: str = "", desc: str = "") -> Tuple[bool, str]:
    """
    Filtre strict 0-token : ne conserve QUE les stages / internships / PFE / Master Thesis / Graduation Internship.
    Écarte immédiatement les CDI / postes Senior / Lead / Staff / Principal / Manager / Ingénieur classique.
    """
    t = (title or "").lower().strip()
    intern_title_pat = r"\b(?:intern|internship|interns|stage|stagiaire|pfe|thesis|m[ée]moire|graduation|co-?op|student\s+intern|working\s+student|trainee|apprentice|praktikum|praktikant|werkstudent|masterarbeit|afstudeer\w*|research\s+intern)\b"
    has_intern_in_title = bool(re.search(intern_title_pat, t))

    # Rejet immédiat des titres Senior / Confirmé / Management sans mention explicite de stage
    senior_pat = r"\b(?:senior|sr\.?|lead|staff|principal|director|head\s+of|vp\b|manager|architect|experienced|mid[\s-]level|cdi|permanent|engineer\s+(?:ii|iii|iv)|level\s+[2-9])\b"
    if re.search(senior_pat, t) and not has_intern_in_title:
        return False, "Poste confirmé / CDI / Senior (pas un stage)"

    if has_intern_in_title:
        return True, ""

    # Si le titre ne dit pas 'Intern/Stage/Thesis', vérifier la description (uniquement si fournie)
    if desc:
        d = desc[:1500].lower()
        if re.search(r"\b(?:6[\s-]month\s+intern|internship\s+program|end[\s-]of[\s-]studies\s+intern|master(?:'s)?\s+thesis|msc\s+thesis|stage\s+de\s+fin\s+d['’][ée]tudes|graduation\s+internship)\b", d):
            return True, ""
        return False, "Poste CDI / Ingénieur classique (aucune mention de stage / thesis)"

    # Sur la carte de recherche seule (sans description) : exiger un signal stage/intern/thesis dans le titre
    return False, "Titre sans mention Stage / Intern / Thesis"


def is_relevant_tech_role(title: str = "", desc: str = "") -> Tuple[bool, str]:
    """
    Filtre métier strict pour le bot : écarte le support client, content management,
    SAP/ABAP, mainframe, QA usine, finance/sales/marketing, freelance, tout en gardant IA/ML/Vision/Cloud/SE/Data.
    """
    t = (title or "").lower().strip()
    combined = f"{title} {desc[:1800]}".lower()

    if t in ("freelance", "freelancer", "contractor"):
        return False, "Mission Freelance (hors stage PFE)"

    non_tech_blacklist = [
        (r"\bcustomer\s+(?:support|success|service)\b", "Support Client / Customer Success"),
        (r"\bsupport\s+client\b", "Support Client"),
        (r"\bdigital\s+content\b", "Digital Content Management"),
        (r"\bcontent\s+management\b", "Content Management"),
        (r"\bsap\b", "SAP / ERP (hors cible IA/Dev)"),
        (r"\babap\b", "SAP ABAP"),
        (r"\bmainframe\b", "Mainframe Finance"),
        (r"\bbusiness\s+development\b", "Business Development / Sales"),
        (r"\bbusiness\s+analyst\b", "Business Analyst"),
        (r"\b(?:financial|finance)\b", "Finance / Comptabilité"),
        (r"\baccounting\b|\baudit(?:or)?\b", "Comptabilité / Audit"),
        (r"\bmarketing\b|\bsales\b|\bcommercial\b", "Marketing / Commercial"),
        (r"\bhuman\s+resources\b|\bhr\s+intern\b|\brecruit(?:er|ment)\b", "Ressources Humaines"),
        (r"\blegal\b|\bjuriste\b|\bcompliance\b", "Juridique / Compliance"),
        (r"\bsupply\s+chain\b|\blogistic(?:s|que)\b|\bprocurement\b", "Logistique / Achats"),
        (r"\bausbildung\b|\bfachinformatiker\b", "Apprentissage lycée allemand (Ausbildung)"),
        (r"\bquality\s+assurance\b.*\bplant\b|\bplant\b.*\bquality\b", "Qualité Industrielle Usine"),
        (r"\bux\s+research\b", "UX Research (non technique)"),
        (r"\bno[\s-]code\b", "Administration No-Code (non ingénierie)"),
        (r"\btraining\s+material\b", "Création de supports de formation"),
        (r"\binternships\s+in\s+bali\b", "Agence de placement Bali"),
    ]

    # Signaux explicites d'un rôle d'ingénierie logicielle / IA / Data dans le titre
    explicit_eng_title_pat = (
        r"\b(?:software|developer|d[ée]veloppeur|engineer|ing[ée]nieur|full[\s-]?stack|back[\s-]?end|front[\s-]?end|"
        r"ai\b|machine\s+learning|deep\s+learning|computer\s+vision|mlops|devops|cloud|data\s+scien\w*|data\s+engineer|"
        r"python|c#|java\b|typescript|react|next\.?js|node\.?js|quantitative|quant\b|sdet|qa\s+automation)\b"
    )
    has_explicit_eng_title = bool(re.search(explicit_eng_title_pat, t))
    hard_non_tech_labels = {
        "Support Client / Customer Success", "Support Client", "Ressources Humaines",
        "Apprentissage lycée allemand (Ausbildung)", "UX Research (non technique)",
        "Administration No-Code (non ingénierie)", "Création de supports de formation",
        "Agence de placement Bali",
    }

    for pat, label in non_tech_blacklist:
        if re.search(pat, t):
            # Ne jamais écarter un vrai poste dev/IA/Data dans la Fintech, Finance, LegalTech, SupplyChainTech, etc.
            if has_explicit_eng_title and label not in hard_non_tech_labels:
                continue
            return False, label

    # Vérification qu'il s'agit bien d'un rôle technique Ingénieur Informatique (IA, ML, Dev, Full Stack, Mobile, Cloud, Data, Systèmes)
    tech_signals = [
        "ai", "artificial intelligence", "intelligence artificielle", "agentic", "llm", "rag",
        "machine learning", "deep learning", "computer vision", "machine vision", "nlp",
        "pytorch", "tensorflow", "python", "data scien", "data engineer", "data analy",
        "mlops", "cloud", "devops", "software", "developer", "développeur", "developpeur",
        "full stack", "full-stack", "fullstack", "backend", "back-end", "frontend", "front-end",
        "web", "mobile", "flutter", "dart", "android", "ios", "computer science", "informatique",
        "java", "c++", "c#", ".net", "typescript", "javascript", "react", "angular", "vue",
        "next.js", "node.js", "php", "symfony", "laravel", "golang", "rust", "sql", "postgresql",
        "database", "api", "microservices", "docker", "kubernetes", "aws", "gcp", "azure",
        "linux", "embedded", "embarqué", "firmware", "cyber", "security", "network", "réseau",
        "systems", "systèmes", "robotics", "autonomous", "neural", "qa automation", "sdet",
    ]
    if any(sig in combined for sig in tech_signals):
        return True, ""
    return False, "Aucun signal technique Ingénieur Informatique / IA / Dev détecté"


def is_unpaid_offer(desc: str = "") -> Tuple[bool, str]:
    """
    Vérifie phrase par phrase si le STAGE lui-même est explicitement non rémunéré ou bénévole.
    Évite les faux positifs Big Tech ('paid volunteer days', 'voluntary EEO disclosure', 'voluntary pension').
    Retourne (True, raison) si non rémunérée, (False, '') sinon.
    """
    t = (desc or "").lower()
    if not t:
        return False, ""

    unpaid_patterns = [
        (r"\bunpaid\b", "Non rémunéré ('unpaid')"),
        (r"\bnon[\s-]r[ée]mun[ée]r[ée]\b", "Non rémunéré"),
        (r"\buncompensated\b", "Non indemnisé ('uncompensated')"),
        (r"\bunremunerated\b", "Non rémunéré ('unremunerated')"),
        (r"\bno\s+(?:financial\s+)?compensation\b", "Aucune compensation financière"),
        (r"\bexpenses\s+only\b", "Remboursement de frais uniquement ('expenses only')"),
        (r"\bno\s+salary\b", "Aucun salaire ('no salary')"),
        (r"\bfor\s+college\s+credit\s+only\b", "Uniquement crédits académiques ('college credit only')"),
        (r"\bb[ée]n[ée]volat\b", "Bénévolat"),
        (r"\bvolunteer\s+(?:internship|intern|position|role|opportunity|program)\b", "Stage bénévole ('volunteer role')"),
        (r"\bvoluntary\s+(?:unpaid|internship)\b", "Stage bénévole ('voluntary internship')"),
    ]
    benign_volunteer_contexts = (
        "volunteer day", "volunteer time", "volunteering", "volunteer leave",
        "voluntary disclosure", "voluntary self", "voluntary benefit", "voluntary pension",
        "equal opportunity", "eeo", "charity", "paid time off",
    )

    sentences = re.split(r"[\n\r.;!?•]+", t)
    for sent in sentences:
        s = sent.strip()
        if not s:
            continue
        if any(ctx in s for ctx in benign_volunteer_contexts):
            continue
        for pat, label in unpaid_patterns:
            if re.search(pat, s):
                # Vérifier qu'il ne s'agit pas d'une négation (ex: 'not unpaid', 'paid, not unpaid')
                if not re.search(r"\b(?:not|never|no|isn't|is\s+not)\s+" + pat, s):
                    return True, label
    return False, ""


def parse_posted_age_hours(text: str = "") -> Optional[float]:
    """Extrait l'âge de publication d'une offre en heures à partir d'un texte FR ou EN."""
    t = (text or "").lower()
    if any(w in t for w in ("just now", "à l'instant", "a l'instant", "moments ago")):
        return 0.1
    m_min = re.search(r"(?:il y a\s+)?(\d+)\s*(?:minute|min)s?(?:\s+ago)?", t)
    if m_min:
        return round(int(m_min.group(1)) / 60.0, 2)
    m_hr = re.search(r"(?:il y a\s+)?(\d+)\s*(?:heure|heures|hour|hours|hr|hrs)(?:\s+ago)?", t)
    if m_hr:
        return float(int(m_hr.group(1)))
    m_day = re.search(r"(?:il y a\s+)?(\d+)\s*(?:jour|jours|day|days)(?:\s+ago)?", t)
    if m_day:
        return float(int(m_day.group(1)) * 24)
    m_wk = re.search(r"(?:il y a\s+)?(\d+)\s*(?:semaine|semaines|week|weeks)(?:\s+ago)?", t)
    if m_wk:
        return float(int(m_wk.group(1)) * 168)
    m_mo = re.search(r"(?:il y a\s+)?(\d+)\s*(?:mois|month|months)(?:\s+ago)?", t)
    if m_mo:
        return float(int(m_mo.group(1)) * 720)
    return None


def should_reject_saturated_offer(
    is_easy_apply: bool,
    applicant_count: Optional[int],
    posted_age_hours: Optional[float],
) -> Tuple[bool, str]:
    """
    Règle 6 exacte :
    - Rejeter UNIQUEMENT si is_easy_apply == True AND applicant_count >= 100 AND posted_age_hours > 96 (> 4 jours).
    - EXCEPTION : Ne JAMAIS rejeter 100+ si posted_age_hours <= 48 OU si portail externe (ATS).
    """
    if not is_easy_apply:
        return False, ""
    if posted_age_hours is not None and posted_age_hours <= 48:
        return False, ""
    if applicant_count is not None and applicant_count >= 100 and posted_age_hours is not None and posted_age_hours > 96:
        return True, f"Easy Apply saturé ({applicant_count}+ candidats et publiée il y a {int(posted_age_hours)}h > 96h)"
    return False, ""



class LinkedInBrowserAgent:
    """Agent d'automatisation de navigation et candidature LinkedIn via Playwright."""

    def __init__(
        self,
        user_data_dir: Optional[str] = None,
        cookies_path: Optional[str] = None,
        headless: bool = False,
        phone_number: str = "+33 7 67 56 07 86",
        candidate_name: str = "Badroudine Bacar",
        candidate_email: str = "badroudinebacar@gmail.com",
    ):
        self.user_data_dir = user_data_dir or str(
            Path(__file__).resolve().parent.parent.parent / "data" / "linkedin_user_profile"
        )
        self.cookies_path = cookies_path or str(
            Path(__file__).resolve().parent.parent.parent / "data" / "cookies.json"
        )
        self.headless = headless
        self.phone_number = phone_number
        self.candidate_name = candidate_name
        self.candidate_email = candidate_email

        self._playwright = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

    # =========================================================================
    # ÉTAPE 1 : GESTION DE SESSION & ANTI-BOT
    # =========================================================================

    def initialize_session(self) -> Page:
        """Lance le navigateur Chromium avec profil persistant ou cookies et contournement anti-bot."""
        Path(self.user_data_dir).mkdir(parents=True, exist_ok=True)
        self._playwright = sync_playwright().start()

        # Arguments avancés pour neutraliser les détections d'automatisation Chromium
        launch_args = [
            "--disable-blink-features=AutomationControlled",
            "--disable-infobars",
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--disable-accelerated-2d-canvas",
            "--no-first-run",
            "--no-default-browser-check",
            "--window-size=1920,1080",
        ]

        print(f"🌐 [Playwright] Initialisation de la session (Profil: {self.user_data_dir})...")
        self.context = self._playwright.chromium.launch_persistent_context(
            user_data_dir=self.user_data_dir,
            headless=self.headless,
            viewport={"width": 1440, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="en-US",
            timezone_id="Europe/Paris",
            args=launch_args,
        )

        # Injection de scripts anti-fingerprint dans chaque page
        self.context.add_init_script(
            """
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            window.navigator.chrome = { runtime: {} };
            Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
            Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en', 'fr-FR', 'fr'] });
            """
        )

        # Injection des cookies exportés si présents
        if os.path.exists(self.cookies_path):
            try:
                with open(self.cookies_path, "r", encoding="utf-8") as f:
                    cookies = json.load(f)
                    clean_cookies = []
                    for c in cookies:
                        if not c.get("name") or c.get("value") is None:
                            continue
                        cookie = {
                            "name": c["name"],
                            "value": c["value"],
                            "domain": c.get("domain", ".linkedin.com"),
                            "path": c.get("path", "/"),
                        }
                        if "sameSite" in c and c["sameSite"] in ("Strict", "Lax", "None"):
                            cookie["sameSite"] = c["sameSite"]
                        if "secure" in c:
                            cookie["secure"] = bool(c["secure"])
                        if "httpOnly" in c:
                            cookie["httpOnly"] = bool(c["httpOnly"])
                        try:
                            self.context.add_cookies([cookie])
                            clean_cookies.append(cookie)
                        except Exception:
                            pass
                    if clean_cookies:
                        print(f"🍪 [Cookies] {len(clean_cookies)} cookies injectés avec succès.")
            except Exception as e:
                print(f"⚠️ [Cookies] Erreur chargement cookies.json: {e}")

        self.page = self.context.new_page()
        self.page.set_default_timeout(30000)
        return self.page

    def dismiss_cookie_banner(self, target_page=None) -> bool:
        """Détecte et accepte ou refuse automatiquement le bandeau de consentement cookies LinkedIn."""
        p = target_page or self.page
        if not p or p.is_closed():
            return False
        for sel in [
            'button:has-text("Accepter")',
            'button:has-text("Accept")',
            'button[action-type="ACCEPT"]',
            'button[data-control-name="ga-cookie-consent-accept"]',
            'button:has-text("Tout accepter")',
            'button:has-text("Refuser")',
            'button:has-text("Reject")',
        ]:
            try:
                btn = p.locator(sel).first
                if btn.count() > 0 and btn.is_visible():
                    print("   🍪 [Cookies] Fermeture automatique du bandeau de consentement LinkedIn...")
                    btn.click(timeout=1500)
                    time.sleep(0.5)
                    return True
            except Exception:
                pass
        return False

    def human_delay(self, min_sec: float = 1.0, max_sec: float = 3.0):
        """Pause naturelle aléatoire simulant l'hésitation humaine."""
        delay = random.uniform(min_sec, max_sec)
        time.sleep(delay)

    def human_mouse_move(self, target_x: float, target_y: float, steps: int = 25):
        """Déplace la souris selon une trajectoire courbe naturelle avec micro-variations."""
        if not self.page:
            return
        start_x = random.randint(100, 500)
        start_y = random.randint(100, 500)

        # Génération d'une courbe de Bézier cubique pour mouvement organique
        control_x1 = start_x + (target_x - start_x) * random.uniform(0.1, 0.4) + random.randint(-40, 40)
        control_y1 = start_y + (target_y - start_y) * random.uniform(0.1, 0.4) + random.randint(-40, 40)
        control_x2 = start_x + (target_x - start_x) * random.uniform(0.6, 0.9) + random.randint(-30, 30)
        control_y2 = start_y + (target_y - start_y) * random.uniform(0.6, 0.9) + random.randint(-30, 30)

        for step in range(steps + 1):
            t = step / steps
            # Formule de Bézier cubique
            x = (1 - t)**3 * start_x + 3 * (1 - t)**2 * t * control_x1 + 3 * (1 - t) * t**2 * control_x2 + t**3 * target_x
            y = (1 - t)**3 * start_y + 3 * (1 - t)**2 * t * control_y1 + 3 * (1 - t) * t**2 * control_y2 + t**3 * target_y
            self.page.mouse.move(x, y)
            time.sleep(random.uniform(0.005, 0.015))

    def human_scroll(self, min_scrolls: int = 2, max_scrolls: int = 5):
        """Défilement réaliste de la page de haut en bas avec retours occasionnels."""
        if not self.page:
            return
        scroll_count = random.randint(min_scrolls, max_scrolls)
        for _ in range(scroll_count):
            delta_y = random.randint(200, 450)
            self.page.mouse.wheel(0, delta_y)
            time.sleep(random.uniform(0.4, 0.9))

        # Parfois, l'humain remonte légèrement pour relire
        if random.random() < 0.4:
            self.page.mouse.wheel(0, -random.randint(100, 200))
            time.sleep(random.uniform(0.3, 0.6))

    def human_type(self, selector: str, text: str):
        """Saisie de texte caractère par caractère avec variations de vitesse réalistes."""
        if not self.page:
            return
        elem = self.page.locator(selector).first
        elem.click()
        time.sleep(random.uniform(0.1, 0.3))
        # Efface le champ s'il y a du contenu préexistant
        elem.fill("")
        for char in text:
            elem.press_sequentially(char, delay=random.uniform(35, 110))
            if random.random() < 0.04:
                time.sleep(random.uniform(0.15, 0.35))  # Micro-pause de réflexion

    def verify_linkedin_login(self) -> bool:
        """Vérifie si la session est bien authentifiée sur LinkedIn (robuste en mode headless)."""
        if not self.page:
            return False
        cookies = self.context.cookies() if self.context else []
        has_li_at = any(c.get("name") == "li_at" and len(c.get("value", "")) > 15 for c in cookies)

        print("🔑 [Session] Vérification de la connexion à LinkedIn...")
        nav_ok = False
        for check_url in ("https://www.linkedin.com/jobs/", "https://www.linkedin.com/feed/"):
            try:
                self.page.goto(check_url, wait_until="commit", timeout=45000)
                self.human_delay(2.5, 3.5)
                nav_ok = True
                break
            except Exception as e:
                print(f"⚠️ [Session] Chargement lent sur {check_url} ({str(e)[:80]}), essai suivant...")
                continue

        try:
            current_url = (self.page.url or "").lower()
            if any(bad in current_url for bad in ("login", "authwall", "signup", "checkpoint/challenge")):
                return False

            if nav_ok:
                logged_in_indicator = self.page.locator(
                    ".global-nav__me, .search-global-typeahead, nav.global-nav, a[href*='/in/'], .feed-identity-module"
                ).first
                try:
                    if logged_in_indicator.is_visible(timeout=5000):
                        print("✅ [Session] Authentification LinkedIn active et valide !")
                        return True
                except Exception:
                    pass

            if has_li_at and not any(bad in current_url for bad in ("login", "authwall", "signup")):
                print("✅ [Session] Session confirmée via le jeton de sécurité 'li_at' !")
                return True

            return nav_ok
        except Exception as e:
            print(f"⚠️ [Session] Avertissement vérification: {e}")
            return has_li_at

    def wait_for_manual_login(self, timeout_sec: int = 300) -> bool:
        """
        Garde le navigateur ouvert et attend que l'utilisateur saisisse ses identifiants.
        Détecte automatiquement la connexion via :
        1. Le jeton maître 'li_at' dans les cookies de session (fiabilité 100%)
        2. Les sélecteurs du DOM (.global-nav, barre de recherche, avatar de profil)
        3. L'URL connectée (/feed, /in/, /home, etc.)
        """
        if not self.page or not self.context:
            return False

        print("\n" + "=" * 70)
        print("🔑 [ACTION REQUISE : CONNEXION À VOTRE COMPTE LINKEDIN]")
        print("La fenêtre Chromium est ouverte devant vous.")
        print("👉 1. Saisissez votre adresse email et votre mot de passe LinkedIn.")
        print("👉 2. Validez le code de sécurité 2FA / CAPTCHA ou les fenêtres 'Ignorer/Plus tard'.")
        print("👉 3. Le bot détecte automatiquement votre session dès que vous êtes connecté.")
        print("=" * 70 + "\n")

        if "login" not in self.page.url and "checkpoint" not in self.page.url:
            try:
                self.page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=25000)
            except Exception:
                pass

        start_time = time.time()
        last_logged = 0

        while time.time() - start_time < timeout_sec:
            try:
                if self.page.is_closed():
                    print("🛑 [Navigateur] Fenêtre fermée par l'utilisateur.")
                    return False

                # 1. Vérification par Cookie maître li_at (session LinkedIn active)
                cookies = self.context.cookies()
                has_li_at = any(c.get("name") == "li_at" and len(c.get("value", "")) > 15 for c in cookies)

                # 2. Vérification par URL sur toutes les pages ouvertes du contexte
                urls = [p.url for p in self.context.pages if not p.is_closed()]
                current_url = self.page.url

                # Termes signalant une page d'authentification ou de vérification de sécurité en cours
                auth_terms = (
                    "/login", "/signup", "/uas/login", "/authwall",
                    "checkpoint/challenge", "checkpoint/v2", "checkpoint/rp",
                    "/checkpoint/", "security/challenge", "captcha", "challenge"
                )
                is_on_auth_page = any(
                    any(term in u.lower() for term in auth_terms)
                    for u in urls
                )
                is_on_app_page = any(
                    any(term in u for term in ("/feed", "/mynetwork", "/jobs", "/in/", "/messaging", "/home"))
                    for u in urls
                )

                # 3. Vérification des éléments du DOM connectés
                dom_connected = False
                for p in self.context.pages:
                    if not p.is_closed():
                        try:
                            loc = p.locator(
                                ".global-nav__me, nav.global-nav, .search-global-typeahead, a[href*='/in/'], .feed-identity-module, [data-control-name='nav.settings_signout']"
                            ).first
                            if loc.is_visible(timeout=400):
                                dom_connected = True
                                break
                        except Exception:
                            pass

                # Déclenchement UNIQUEMENT si on est réellement sorti des pages de login/checkpoint
                if (dom_connected and not is_on_auth_page) or (has_li_at and not is_on_auth_page and is_on_app_page):
                    print("\n🎉 [Succès] Connexion LinkedIn confirmée !")

                    # Redirection proactive vers /feed si resté sur une page intermédiaire
                    if not is_on_auth_page and "/feed" not in current_url:
                        try:
                            print("🧭 [Navigation] Accès au fil d'actualité LinkedIn (/feed)...")
                            self.page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=15000)
                            time.sleep(2)
                        except Exception:
                            pass

                    # Sauvegarde des cookies pour réutilisation transparente
                    try:
                        clean_cookies = self.context.cookies()
                        with open(self.cookies_path, "w", encoding="utf-8") as f:
                            json.dump(clean_cookies, f, indent=2)
                        print(f"🍪 [Cookies] {len(clean_cookies)} cookies exportés dans '{self.cookies_path}'.")
                        print(f"📁 [Profil] Session sauvegardée dans '{self.user_data_dir}'.")
                    except Exception as ce:
                        print(f"ℹ️ [Note cookies]: {ce}")
                    return True

                # Message d'avancement toutes les 10 secondes
                elapsed = int(time.time() - start_time)
                if elapsed - last_logged >= 10:
                    last_logged = elapsed
                    rem = int(timeout_sec - elapsed)
                    if any("checkpoint" in u.lower() or "challenge" in u.lower() for u in urls):
                        print(f"🛡️ [Vérification Sécurité / 2FA] Code ou validation e-mail détecté. Veuillez valider sur l'écran ! ({rem}s restantes)")
                    elif has_li_at:
                        print(f"⏳ Jeton détecté, finalisation de la session en cours... ({rem}s restantes)")
                    else:
                        print(f"⏳ En attente de vos identifiants LinkedIn... ({rem}s restantes)")

            except Exception:
                pass
            time.sleep(1.5)

        print("⏱️ [Délai dépassé] Temps d'attente de connexion expiré (5 minutes).")
        return False

    # =========================================================================
    # ÉTAPE 2 : SCRAPING DE LA FILE D'ATTENTE (SOURCING EASY APPLY)
    # =========================================================================

    def _safe_goto(self, url: str, timeout_ms: int = 35000) -> bool:
        """Navigation Playwright résiliente : essaie domcontentloaded puis repli sur commit sans jamais planter."""
        if not self.page:
            return False
        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            return True
        except Exception as e1:
            print(f"   ⚠️ [Navigation Lente] Timeout domcontentloaded ({str(e1)[:70]}), reprise en mode 'commit'...")
            try:
                self.page.goto(url, wait_until="commit", timeout=timeout_ms)
                time.sleep(3.0)
                return True
            except Exception as e2:
                print(f"   ⚠️ [Navigation Échouée] Impossible de charger l'URL ({str(e2)[:80]}). Piste/offre passée proprement.")
                return False

    def search_easy_apply_jobs(
        self,
        keywords: str = "Machine Learning Stage",
        location: str = "Suisse",
        max_jobs: int = 15,
        applied_ids: Optional[set] = None,
        easy_apply_only: bool = True,
        exclude_france: bool = True,
        under_10_applicants: bool = False,
        max_applicants_threshold: int = 100,
        time_filter: str = "24h",
        start_offset: int = 0,
        internship_only: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Navigue sur LinkedIn Jobs avec filtres optionnels 'Candidature simplifiée' (f_AL=true),
        'Stage / Internship' (f_E=1), 'Dernières 24h/Semaine' (f_TPR) et geoId précis.
        """
        if not self.page:
            raise RuntimeError("La page Playwright n'est pas initialisée.")

        applied_ids = applied_ids or set()
        jobs_queue: List[Dict[str, Any]] = []

        import urllib.parse
        encoded_kw = urllib.parse.quote(keywords)
        encoded_loc = urllib.parse.quote(location)
        al_param = "&f_AL=true" if easy_apply_only else ""
        # f_E=1 : filtre officiel LinkedIn Niveau d'expérience = Stage / Internship
        exp_param = "&f_E=1" if internship_only else ""
        # Filtre f_EA=true (< 10 candidats) retiré définitivement pour maximiser le volume d'offres
        ea_param = ""

        # Paramètre temporel LinkedIn (24h = r86400, semaine = r604800)
        tpr_param = ""
        if time_filter == "24h":
            tpr_param = "&f_TPR=r86400"
        elif time_filter == "week":
            tpr_param = "&f_TPR=r604800"

        # Mapping geoId LinkedIn officiel
        GEO_IDS = {
            "europe": "91000002",
            "union européenne": "91000002",
            "european union": "91000002",
            "ue": "91000002",
            "suisse": "106693272",
            "switzerland": "106693272",
            "schweiz": "106693272",
            "luxembourg": "104042105",
            "belgique": "100565514",
            "belgium": "100565514",
            "allemagne": "101282230",
            "germany": "101282230",
            "pays-bas": "102890719",
            "netherlands": "102890719",
            "irlande": "104738515",
            "ireland": "104738515",
            "suède": "105117694",
            "sweden": "105117694",
            "espagne": "105646813",
            "spain": "105646813",
            "italie": "103350119",
            "italy": "103350119",
            "france": "105015875",
        }
        loc_key = (location or "").lower().strip()
        geo_id = GEO_IDS.get(loc_key)
        geo_param = f"&geoId={geo_id}" if geo_id else ""

        start_param = f"&start={start_offset}" if start_offset > 0 else ""
        search_url = (
            f"https://www.linkedin.com/jobs/search/?keywords={encoded_kw}"
            f"&location={encoded_loc}{geo_param}{al_param}{exp_param}{ea_param}{tpr_param}&sortBy=DD{start_param}"
        )

        filter_parts = []
        if internship_only:
            filter_parts.append("Stage/Intern (f_E=1)")
        if easy_apply_only:
            filter_parts.append("Easy Apply")
        else:
            filter_parts.append("Easy Apply + Portails Externes")
        if under_10_applicants and max_applicants_threshold <= 10:
            filter_parts.append("Moins de 10 candidats (f_EA=true)")
        else:
            filter_parts.append("Toutes concurrences (Règle 6 : ATS externes & <=48h autorisés)")
        if time_filter == "24h":
            filter_parts.append("Dernières 24h (f_TPR=r86400)")
        elif time_filter == "week":
            filter_parts.append("Semaine passée (f_TPR=r604800)")
        filter_label = " | ".join(filter_parts)

        self.last_raw_cards_count = 0
        print(f"\n🔍 [Sourcing] Navigation vers les offres LinkedIn ({filter_label}) : {keywords} ({location})")
        if not self._safe_goto(search_url, timeout_ms=40000):
            return jobs_queue
        self.human_delay(2.0, 3.5)

        # Scroll dédié du panneau scrollable de GAUCHE (liste des offres LinkedIn)
        # Sans ce scroll interne, LinkedIn ne charge en lazy-load que 4 à 7 cartes sur 25 !
        try:
            for step_idx in range(7):
                scrolled = self.page.evaluate(
                    """(step) => {
                        const selectors = [
                            '.jobs-search-results-list',
                            '.scaffold-layout__list',
                            'div[class*="jobs-search-results-list"]',
                            'div[class*="scaffold-layout__list"]'
                        ];
                        let container = null;
                        for (const sel of selectors) {
                            const el = document.querySelector(sel);
                            if (el && el.scrollHeight > el.clientHeight + 50) {
                                container = el;
                                break;
                            }
                        }
                        if (!container) {
                            const card = document.querySelector("[componentkey*='job-card'], li[data-occludable-job-id], .job-card-container");
                            let p = card ? card.parentElement : null;
                            while (p && p !== document.body) {
                                const style = window.getComputedStyle(p);
                                if ((style.overflowY === 'auto' || style.overflowY === 'scroll') && p.scrollHeight > p.clientHeight + 50) {
                                    container = p;
                                    break;
                                }
                                p = p.parentElement;
                            }
                        }
                        if (container) {
                            const target = Math.min(container.scrollHeight, Math.floor((container.scrollHeight / 6) * (step + 1)));
                            container.scrollTop = target;
                            return true;
                        }
                        window.scrollBy(0, 600);
                        return false;
                    }""",
                    step_idx,
                )
                time.sleep(random.uniform(0.35, 0.65))
        except Exception:
            self.human_scroll(min_scrolls=4, max_scrolls=6)

        # Sélection des cartes d'offres (support LinkedIn 2026 connecté et interfaces classiques)
        cards_selectors = [
            "li[data-occludable-job-id]",
            ".jobs-search-results-list ul li[data-occludable-job-id]",
            ".scaffold-layout__list-container li.jobs-search-results__list-item",
            "div.job-card-container",
            "div[role='button'][componentkey*='job-card']",
            "[componentkey*='job-card-component-ref-']",
        ]

        found_cards = []
        for sel in cards_selectors:
            elements = self.page.locator(sel).all()
            if elements:
                found_cards = elements
                break

        seen_ids = set()
        unique_page_ids = set()
        import re

        for card in found_cards:
            if len(jobs_queue) >= max_jobs:
                break
            try:
                # 1. Extraction du Job ID
                raw_id = ""
                raw_id = card.get_attribute("data-occludable-job-id") or card.get_attribute("data-job-id") or ""
                if not raw_id:
                    comp_key = card.get_attribute("componentkey") or ""
                    if "job-card-component-ref-" in comp_key:
                        raw_id = comp_key.split("job-card-component-ref-")[-1].strip()

                if not raw_id:
                    link_elem = card.locator("a[href*='/jobs/view/'], a.job-card-list__title--link").first
                    href = link_elem.get_attribute("href") or ""
                    if "/view/" in href:
                        raw_id = href.split("/view/")[1].split("/")[0].split("?")[0]

                if not raw_id or raw_id in seen_ids:
                    continue

                # Dédoublonnage DOM immédiat (évite les logs en double et compte exactement les cartes uniques)
                seen_ids.add(raw_id)
                unique_page_ids.add(raw_id)

                if raw_id in applied_ids:
                    continue

                # 2. Extraction du texte brut de la carte pour détection rapide
                full_text = card.inner_text().strip()
                lower_text = full_text.lower()

                # FILTRE A : Détection d'offres fermées ou déjà postulées directement sur la carte
                closed_card_keywords = (
                    "les candidatures ne sont plus acceptées",
                    "no longer accepting applications",
                    "candidatures fermées",
                    "offre fermée",
                    "offre expirée",
                    "candidature envoyée",
                    "déjà postulé",
                )
                if any(cw in lower_text for cw in closed_card_keywords):
                    print(f"   🚫 [Carte Offre Fermée / Déjà Postulée] Ignorée dès la liste : {raw_id}")
                    continue

                # FILTRE B : Règle 6 exacte (ne rejeter sur la carte que les Easy Apply >= 100 candidats ET > 96h)
                if under_10_applicants:
                    card_is_easy = ("candidature simplifiée" in lower_text or "easy apply" in lower_text)
                    card_age_hours = parse_posted_age_hours(lower_text)
                    reported_count: Optional[int] = None
                    if (
                        "plus de 100" in lower_text
                        or "over 100" in lower_text
                        or "100+ " in lower_text
                        or "> 100" in lower_text
                        or ">100" in lower_text
                        or "plus de 200" in lower_text
                    ):
                        reported_count = 100
                    else:
                        cand_m = re.search(r"(\d+)\s*(?:candidatures|candidats|applicants|postulants|personnes?\s+ont\s+cliqu|people\s+clicked)", lower_text)
                        if cand_m:
                            reported_count = int(cand_m.group(1))

                    reject_sat, sat_reason = should_reject_saturated_offer(
                        is_easy_apply=card_is_easy,
                        applicant_count=reported_count,
                        posted_age_hours=card_age_hours,
                    )
                    if reject_sat:
                        print(f"   🚫 [Filtre Règle 6] Écartée dès la recherche : {sat_reason}.")
                        continue

                raw_lines = [
                    l.strip()
                    for l in full_text.split("\n")
                    if l.strip() and not l.strip().startswith("Consulté") and not l.strip().startswith("Promu") and not l.strip().startswith("Viewed") and not l.strip().startswith("Promoted")
                ]
                lines = []
                for l in raw_lines:
                    clean_l = re.sub(r"\s*\((?:offre d’emploi vérifiée|verified job)\)", "", l, flags=re.IGNORECASE).strip()
                    if clean_l and clean_l not in lines:
                        lines.append(clean_l)

                # Titre précis
                clean_title = ""
                try:
                    title_elem = card.locator(".job-card-list__title--link, a.job-card-container__link, [data-control-name='job_card_title'], strong").first
                    if title_elem.count() > 0:
                        clean_title = re.sub(r"\s*\((?:offre d’emploi vérifiée|verified job)\)", "", title_elem.inner_text().strip(), flags=re.IGNORECASE).strip()
                except Exception:
                    pass
                if not clean_title:
                    raw_title = lines[0] if lines else "Poste IA / Data"
                    clean_title = re.sub(r"^(Sélectionné,\s*|Nouveau\s*|Recherche\s*)", "", raw_title, flags=re.IGNORECASE).strip()

                # Entreprise précise
                company = ""
                try:
                    comp_elem = card.locator(".artdeco-entity-lockup__subtitle, .job-card-container__primary-description, [class*='company-name']").first
                    if comp_elem.count() > 0:
                        cand_comp = comp_elem.inner_text().strip()
                        if cand_comp and cand_comp.lower() != clean_title.lower():
                            company = cand_comp
                except Exception:
                    pass
                if not company:
                    for l in lines[1:]:
                        if l.lower() != clean_title.lower():
                            company = l
                            break
                    if not company:
                        company = "Entreprise Internationale"

                # Localisation précise
                loc = ""
                try:
                    loc_elem = card.locator(".artdeco-entity-lockup__caption, .job-card-container__metadata-item, [class*='job-card-container__metadata']").first
                    if loc_elem.count() > 0:
                        cand_loc = loc_elem.inner_text().strip()
                        if cand_loc and cand_loc.lower() != company.lower() and cand_loc.lower() != clean_title.lower():
                            loc = cand_loc
                except Exception:
                    pass
                if not loc:
                    for l in lines[2:]:
                        if l.lower() != company.lower() and l.lower() != clean_title.lower():
                            loc = l
                            break
                    if not loc:
                        loc = location

                # 3. Filtre strict Stage / Internship / Thesis sur le titre de la carte (0 token)
                is_intern_card, intern_reject = is_internship_or_thesis(clean_title)
                if not is_intern_card:
                    print(f"   🚫 [Filtre Stage] Offre CDI/Ingénieur écartée dès la liste : {clean_title} ({intern_reject})")
                    continue

                # 4. Filtre EILCO Mobilité Internationale (Interdiction de postuler en France)
                # Sur LinkedIn FR, les villes françaises n'affichent PAS ", France" (ex: "Bourges", "Châtillon", "Olivet").
                # Si la carte est clairement en français (F/H, H/F, Stage, Développeur...) sans mention Suisse/Belgique/Luxembourg -> France !
                is_fr_card_title = bool(
                    re.search(r"\b(?:f/h|h/f|d[ée]veloppeur|d[ée]veloppeuse|stagiaire|ing[ée]nieur|stage\s+(?:de|en|logiciel|syst[èe]me|architecture|optimisation|d[ée]veloppement|ia|data|pfe))\b", clean_title.lower())
                )
                if exclude_france and (
                    is_france_location(loc)
                    or is_france_location(clean_title)
                    or (is_fr_card_title and not is_allowed_francophone_abroad(f"{loc} {clean_title}"))
                ):
                    print(f"   🚫 [Filtre EILCO] Offre en France écartée : {clean_title} ({loc})")
                    continue

                job_url = f"https://www.linkedin.com/jobs/view/{raw_id}/"

                jobs_queue.append({
                    "id": raw_id,
                    "title": clean_title,
                    "company": company,
                    "location": loc,
                    "url": job_url,
                })
            except Exception as e:
                continue

        self.last_raw_cards_count = len(unique_page_ids)
        print(f"📋 [Sourcing] {len(unique_page_ids)} offre(s) unique(s) chargée(s) sur la page (après scroll liste).")
        print(f"✨ [Sourcing] File d'attente prête : {len(jobs_queue)} nouvelle(s) offre(s) retenue(s) (Actives & Hors France).")
        return jobs_queue

    # =========================================================================
    # ÉTAPE 3 : CONTRÔLE PRÉALABLE (CLÔTURE & CONCURRENCE DE L'OFFRE)
    # =========================================================================

    def check_if_job_closed(self) -> Tuple[bool, str]:
        """
        Vérifie sur la page de détail si l'offre est expirée ou si les candidatures ne sont plus acceptées.
        Retourne (is_closed: bool, reason: str).
        """
        if not self.page:
            return False, ""
        try:
            # 1. Vérification des bannières et messages d'erreur explicites de LinkedIn
            closed_selectors = [
                ".artdeco-inline-feedback--error",
                ".artdeco-inline-feedback",
                ".jobs-details-top-card__apply-error",
                "span:has-text('Les candidatures ne sont plus acceptées')",
                "span:has-text('No longer accepting applications')",
                "div:has-text('Cette offre d’emploi est fermée')",
                "div:has-text('Cette offre n’est plus disponible')",
                "div:has-text('This job is closed')",
                "div:has-text('This job is no longer accepting applications')",
                "p:has-text('No longer accepting applications')",
                "p:has-text('Les candidatures ne sont plus acceptées')",
            ]
            for sel in closed_selectors:
                loc = self.page.locator(sel).first
                if loc.is_visible():
                    txt = loc.inner_text().strip()
                    if any(term in txt.lower() for term in (
                        "ne sont plus acceptées",
                        "no longer accepting",
                        "est fermée",
                        "is closed",
                        "n'est plus disponible",
                        "candidature envoyée",
                        "already applied",
                    )):
                        return True, txt

            # 2. Vérification du texte global dans la zone d'en-tête de l'offre
            for header_sel in [
                ".job-details-jobs-unified-top-card",
                ".jobs-unified-top-card",
                ".jobs-box__html-content",
                "main",
            ]:
                header_elem = self.page.locator(header_sel).first
                if header_elem.is_visible():
                    header_txt = header_elem.inner_text().lower()
                    if "les candidatures ne sont plus acceptées" in header_txt:
                        return True, "Les candidatures ne sont plus acceptées"
                    if "no longer accepting applications" in header_txt:
                        return True, "No longer accepting applications"
                    if "cette offre d'emploi est fermée" in header_txt or "cette offre est fermée" in header_txt:
                        return True, "Cette offre est fermée"
                    if "candidature envoyée" in header_txt or "already applied" in header_txt:
                        return True, "Candidature déjà envoyée par le passé"
        except Exception:
            pass
        return False, ""

    def extract_applicant_count_on_page(self) -> Optional[int]:
        """
        Extrait le nombre réel de candidats ou de clics sur postuler affiché sur la page de détail de l'offre.
        Évite strictement les faux positifs (comme la taille de l'entreprise '50 employés' ou '50 autres offres').
        Gère à 100% :
        - Les candidatures Easy Apply directes ("Plus de 100 candidatures", "4 candidats")
        - Les offres avec redirection externe ("Plus de 100 personnes ont cliqué sur Postuler")
        - Les statuts de faible concurrence ("Moins de 10 candidatures", "Be among the first 25 applicants")
        Retourne le nombre (ex: 5 pour 'Moins de 10', 100 pour 'Plus de 100') ou None.
        """
        if not self.page:
            return None
        import re
        try:
            # 1. Sélecteurs stricts limités à l'en-tête de l'offre (JAMAIS 'main' qui lit toute la page)
            top_card_selectors = [
                ".job-details-jobs-unified-top-card__primary-description",
                ".jobs-unified-top-card__primary-description",
                ".jobs-unified-top-card__subtitle-secondary-grouping",
                ".jobs-unified-top-card__job-insight",
                ".job-details-jobs-unified-top-card",
                ".jobs-unified-top-card",
            ]
            for t_sel in top_card_selectors:
                elements = self.page.locator(t_sel).all()
                for tc in elements:
                    if not tc.is_visible():
                        continue
                    txt = tc.inner_text().strip().lower()

                    # Élimination immédiate des mentions parasites non liées aux candidatures
                    if any(ign in txt for ign in [
                        "offres d'emploi", "autres offres", "other jobs", "jobs available",
                        "employés", "employees", "salariés", "taille de l'entreprise", "company size"
                    ]):
                        continue

                    # Priorité A : Détection des badges de candidature précoce / faible concurrence (< 10 ou < 25)
                    if any(early in txt for early in [
                        "moins de 10", "under 10", "10 premiers", "first 10",
                        "first 25 applicants", "25 premiers candidats",
                        "be among the first", "soyez parmi les premiers",
                        "early applicant", "premier candidat", "premiers candidats"
                    ]):
                        return 5

                    # Priorité B : Détection d'alerte haute concurrence strictement liée aux candidatures/clics
                    if any(s in txt for s in [
                        "plus de 100 personnes ont cliqué", "over 100 people clicked",
                        "plus de 100 candidatures", "plus de 100 candidats",
                        "over 100 applicants", "over 100 applications",
                        "100+ applicants", "100+ candidatures", "> 100 candidats"
                    ]):
                        return 100

                    if any(s in txt for s in [
                        "plus de 50 personnes ont cliqué", "over 50 people clicked",
                        "plus de 50 candidatures", "plus de 50 candidats",
                        "over 50 applicants", "over 50 applications",
                        "50+ applicants", "50+ candidatures"
                    ]):
                        return 50

                    if any(s in txt for s in [
                        "plus de 25 personnes ont cliqué", "over 25 people clicked",
                        "plus de 25 candidatures", "plus de 25 candidats",
                        "over 25 applicants", "over 25 applications"
                    ]):
                        return 25

                    # Priorité C : Extraction regex précise liant le nombre à un terme de postulation
                    click_m = re.search(
                        r"(\d+)\s*(?:personnes?\s+ont\s+cliqu|people\s+clicked|candidatures?|candidats?|applicants?|postulants?)",
                        txt
                    )
                    if click_m:
                        return int(click_m.group(1))

                    over_m = re.search(
                        r"(?:plus de|over|\+ de|>)\s*(\d+)\s*(?:personnes|people|candidat|applicant|postul)",
                        txt
                    )
                    if over_m:
                        return int(over_m.group(1)) + 5
        except Exception:
            pass
        return None

    @staticmethod
    def extract_emails_from_text(text: str = "") -> List[str]:
        """Extrait les adresses email de contact recruteur valides depuis une description d'offre."""
        raw_emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text or "")
        ignored = (
            "noreply", "no-reply", "donotreply", "example.com", "linkedin.com",
            "privacy@", "gdpr@", "dpo@", "legal@", "support@", "badroudinebacar@",
            "abuse@", "security@", "press@", "media@",
        )
        valid: List[str] = []
        for em in raw_emails:
            em_low = em.lower().strip()
            if any(ig in em_low for ig in ignored):
                continue
            if em_low not in valid:
                valid.append(em.strip())
        return valid

    def extract_recruiter_contact(self, desc: str = "") -> Dict[str, str]:
        """
        Extrait les coordonnées réelles du recruteur / hiring manager depuis la page LinkedIn
        ('Meet the hiring team' / 'Rencontrez l'équipe de recrutement') et/ou un email dans l'offre.
        Retourne {} si aucun contact exploitable (email ou profil LinkedIn) n'est trouvé.
        """
        contact: Dict[str, str] = {}
        emails = self.extract_emails_from_text(desc)
        if emails:
            contact["email"] = emails[0]

        if self.page:
            try:
                hirer_selectors = [
                    ".hirer-card__hirer-information a[href*='/in/']",
                    ".jobs-poster__name-link[href*='/in/']",
                    "div[class*='hirer'] a[href*='/in/']",
                    "section:has-text('Meet the hiring team') a[href*='/in/']",
                    "section:has-text('équipe de recrutement') a[href*='/in/']",
                ]
                for sel in hirer_selectors:
                    el = self.page.locator(sel).first
                    if el.count() > 0:
                        href = (el.get_attribute("href") or "").split("?")[0].strip()
                        name = (el.inner_text() or "").strip().splitlines()[0] if el.is_visible() else ""
                        if href and "/in/" in href:
                            if href.startswith("/"):
                                href = f"https://www.linkedin.com{href}"
                            contact["linkedin_url"] = href
                            if name:
                                contact["name"] = name[:80]
                            break
            except Exception:
                pass

        return contact if (contact.get("email") or contact.get("linkedin_url")) else {}

    def extract_posted_age_hours(self) -> Optional[float]:
        """Extrait l'âge de publication (en heures) affiché dans l'en-tête de la page détail LinkedIn."""
        if not self.page:
            return None
        try:
            top_card_selectors = [
                ".job-details-jobs-unified-top-card__primary-description",
                ".jobs-unified-top-card__primary-description",
                ".jobs-unified-top-card__subtitle-secondary-grouping",
                ".job-details-jobs-unified-top-card",
                ".jobs-unified-top-card",
            ]
            for t_sel in top_card_selectors:
                for tc in self.page.locator(t_sel).all():
                    if not tc.is_visible():
                        continue
                    age_h = parse_posted_age_hours(tc.inner_text())
                    if age_h is not None:
                        return age_h
        except Exception:
            pass
        return None

    # =========================================================================
    # ÉTAPE 4 : SOUMISSION DU FORMULAIRE (CANDIDATURE SIMPLIFIÉE)
    # =========================================================================

    def scrape_job_description(self, job_url: str) -> str:
        """Extrait la description brute du poste (sans rechargement si la page est déjà sur l'offre)."""
        if not self.page:
            return ""
        try:
            current = self.page.url
            # Si on n'est pas encore sur cette offre, naviguer vers l'URL
            if job_url not in current and ("/view/" not in current or job_url.split("/view/")[-1].split("/")[0] not in current):
                if not self._safe_goto(job_url, timeout_ms=35000):
                    return ""
                self.human_delay(1.5, 2.5)
                self.human_scroll(min_scrolls=2, max_scrolls=4)

            # Clic éventuel sur "Voir plus" / "Show more"
            show_more = self.page.locator("button.jobs-description__footer-button, button[aria-label*='more'], button[aria-label*='plus']").first
            if show_more.is_visible():
                show_more.click()
                time.sleep(0.5)

            for sel in [
                ".jobs-description-content__text",
                "#job-details",
                ".jobs-description__content",
                ".jobs-box__html-content",
                ".jobs-description",
                "article",
                "main#workspace",
                "main",
            ]:
                desc_elem = self.page.locator(sel).first
                if desc_elem.is_visible():
                    text = desc_elem.inner_text().strip()
                    if len(text) > 50:
                        return text
            return ""
        except Exception as e:
            print(f"⚠️ [Description] Erreur extraction texte offre: {e}")
            return ""

    def enrich_job_details(self, job: Dict[str, Any]) -> Dict[str, Any]:
        """Extrait les informations exactes de l'entreprise, du titre et du lieu depuis la vue détaillée de l'offre."""
        if not self.page:
            return job
        try:
            # 1. Titre exact
            for sel in ["h1.job-details-jobs-unified-top-card__job-title", "h1.top-card-layout__title", ".jobs-unified-top-card__job-title", "h1"]:
                elem = self.page.locator(sel).first
                if elem.is_visible():
                    t = elem.inner_text().strip()
                    if t and 3 < len(t) < 140:
                        job["title"] = t
                        break

            # 2. Entreprise exacte (priorité aux liens /company/ qui pointent toujours vers l'employeur réel)
            for sel in [
                ".job-details-jobs-unified-top-card__company-name a",
                ".job-details-jobs-unified-top-card__company-name",
                "main a[href*='/company/']",
                "a[href*='/company/']",
                "a.topcard__org-name-link",
                ".jobs-unified-top-card__company-name a",
                ".jobs-unified-top-card__company-name",
            ]:
                elems = self.page.locator(sel).all()
                matched_comp = False
                for elem in elems[:5]:
                    try:
                        if elem.is_visible():
                            c = elem.inner_text().strip()
                            if c and 1 < len(c) < 80 and c.lower() != (job.get("title") or "").lower() and not any(w in c.lower() for w in ("intern", "stage", "engineer", "poste", "thesis", "developer")):
                                job["company"] = c
                                matched_comp = True
                                break
                    except Exception:
                        continue
                if matched_comp:
                    break

            # 3. Localisation exacte
            for sel in [
                ".job-details-jobs-unified-top-card__primary-description-container .tvm__text",
                ".job-details-jobs-unified-top-card__bullet",
                "span.topcard__flavor--bullet",
                ".jobs-unified-top-card__bullet",
            ]:
                elem = self.page.locator(sel).first
                if elem.is_visible():
                    l = elem.inner_text().strip()
                    if l and len(l) > 2 and l != job.get("company") and l != job.get("title"):
                        job["location"] = l
                        break
        except Exception:
            pass
        return job

    def detect_job_apply_type(self) -> Dict[str, Any]:
        """
        Détermine si l'offre sur la page courante est 'easy_apply' ou 'external',
        et extrait l'élément interactif correspondant.
        """
        if not self.page:
            return {"type": "none"}

        # 1. Vérification Easy Apply (Candidature simplifiée)
        for sel in [
            "button.jobs-apply-button:has-text('Candidature simplifiée')",
            "button.jobs-apply-button:has-text('Easy Apply')",
            "button:has-text('Candidature simplifiée')",
            "button:has-text('Easy Apply')",
        ]:
            elem = self.page.locator(sel).first
            if elem.is_visible():
                return {"type": "easy_apply", "locator": elem}

        # 2. Vérification bouton externe (Apply on company website)
        for sel in [
            "a.jobs-apply-button",
            "button.jobs-apply-button",
            "a[href*='linkedin.com/jobs/view/externalApply']",
            "button:has-text('Postuler')",
            "button:has-text('Apply')",
            "a:has-text('Postuler')",
            "a:has-text('Apply')",
        ]:
            elem = self.page.locator(sel).first
            if elem.is_visible():
                href = elem.get_attribute("href") or ""
                return {"type": "external", "href": href, "locator": elem}

        return {"type": "unknown"}

    def extract_external_apply_url(self) -> Optional[str]:
        """
        Extrait l'URL externe réelle de postulation sur le site recruteur :
        - Inspecte le bouton externe (href direct).
        - Ouvre le popup si nécessaire.
        - Franchit automatiquement le bandeau cookies LinkedIn ("LinkedIn respecte votre confidentialité").
        - Franchit automatiquement l'interstitiel LinkedIn ("Vous quittez LinkedIn" / "Si vous faites confiance à ce lien").
        - Récupère l'URL de redirection finale sur le site employeur / ATS.
        """
        if not self.page:
            return None
        try:
            # 1. Vérification si un lien direct externe (non-LinkedIn) est présent dans le DOM
            for sel in [
                "a.jobs-apply-button[href]",
                "a[data-job-id][href*='apply']",
                "a:has-text('Postuler')[href]",
                "a:has-text('Apply')[href]",
            ]:
                try:
                    link = self.page.locator(sel).first
                    if link.count() > 0 and link.is_visible():
                        href = link.get_attribute("href") or ""
                        # Si le lien pointe déjà directement vers un domaine tiers
                        if href.startswith("http") and "linkedin.com" not in href:
                            return href
                except Exception:
                    pass

            # 2. Clic sur le bouton de candidature externe avec écoute de popup
            ext_btn = self.page.locator(
                "button.jobs-apply-button, a.jobs-apply-button, button:has-text('Postuler'), button:has-text('Apply'), a:has-text('Postuler'), a:has-text('Apply')"
            ).first

            if ext_btn.count() > 0 and ext_btn.is_visible():
                popup_page = None
                try:
                    with self.page.expect_popup(timeout=8000) as popup_info:
                        ext_btn.click()
                    popup_page = popup_info.value
                except Exception:
                    pass

                if popup_page:
                    try:
                        popup_page.wait_for_load_state("domcontentloaded", timeout=12000)
                        time.sleep(1.5)

                        # Étape A : Fermeture du bandeau cookies LinkedIn sur le popup
                        self.dismiss_cookie_banner(popup_page)

                        # Étape B : Détection de l'interstitiel "Vous quittez LinkedIn"
                        body_txt = popup_page.inner_text("body").lower() if popup_page.locator("body").count() > 0 else ""
                        is_leaving = "quittez linkedin" in body_txt or "leaving linkedin" in body_txt or "externalapply" in popup_page.url.lower()

                        if is_leaving:
                            print("   🔄 [Interstitiel Détecté] Page 'Vous quittez LinkedIn' détectée dans le popup...")
                            # Recherche du lien cliquable affiché au centre de la page (ex: recruitics, company career)
                            redirect_elem = popup_page.locator("a[href^='http']:not([href*='linkedin.com'])").first
                            if redirect_elem.count() > 0 and redirect_elem.is_visible():
                                target_url = redirect_elem.get_attribute("href") or ""
                                print(f"   👉 [Lien Sortant Trouvé] {target_url[:80]}...")
                                try:
                                    redirect_elem.click(timeout=3000)
                                    popup_page.wait_for_load_state("domcontentloaded", timeout=10000)
                                    time.sleep(2.0)
                                    final_url = popup_page.url
                                    if "linkedin.com" not in final_url:
                                        target_url = final_url
                                except Exception:
                                    pass

                                popup_page.close()
                                return target_url

                        # Attente d'éventuelle redirection HTTP automatique vers le site employeur
                        for _ in range(5):
                            if "linkedin.com" not in popup_page.url:
                                break
                            time.sleep(1.0)

                        final_url = popup_page.url
                        popup_page.close()
                        return final_url
                    except Exception as pe:
                        print(f"ℹ️ [Popup Traitement] : {pe}")
                        if popup_page and not popup_page.is_closed():
                            popup_page.close()
        except Exception as e:
            print(f"ℹ️ [Externe] Détection URL via popup : {e}")
        return None

    @staticmethod
    def _choose_select_option(question_text: str, options: List[Tuple[str, str]]) -> Optional[str]:
        """
        Sélection sémantique d'une option dans un <select> LinkedIn Easy Apply.
        Évite le bug critique qui sélectionnait index=1 ('None') pour l'anglais (TOEIC 905 C1).
        """
        valid_opts = [
            (val, lbl)
            for (val, lbl) in options
            if lbl.strip()
            and not any(ph in lbl.lower() for ph in ("select an option", "sélectionnez", "choose", "please select", "auswählen"))
        ]
        if not valid_opts:
            return None

        q = (question_text or "").lower()

        def _pick_by_keywords(keywords: Tuple[str, ...]) -> Optional[str]:
            for kw in keywords:
                for val, lbl in valid_opts:
                    if kw in lbl.lower() or kw in (val or "").lower():
                        return val
            return None

        # 1. Niveau d'anglais -> C1 / Full professional / Fluent (JAMAIS 'None')
        if any(w in q for w in ("english", "anglais", "englisch")):
            chosen = _pick_by_keywords((
                "full professional", "professional working", "professional",
                "fluent", "c1", "advanced", "bilingual", "native", "courant", "verhandlungssicher",
            ))
            if chosen is not None:
                return chosen

        # 2. Niveau de français -> Native / Bilingual
        if any(w in q for w in ("french", "français", "francais", "französisch")):
            chosen = _pick_by_keywords((
                "native", "bilingual", "langue maternelle", "maternelle",
                "c2", "fluent", "full professional", "professional",
            ))
            if chosen is not None:
                return chosen

        # 3. Autres langues locales non maîtrisées -> honnête (None / Elementary)
        if any(w in q for w in ("german", "deutsch", "dutch", "nederlands", "spanish", "español", "italian", "finnish", "polish", "swedish", "danish", "norwegian")):
            chosen = _pick_by_keywords(("none", "aucun", "gar nicht", "no ", "beginner", "elementary", "basic", "limited", "a1"))
            if chosen is not None:
                return chosen

        # 4. Visa / Parrainage -> No (citoyen UE, aucun visa requis)
        if any(w in q for w in ("sponsor", "parrainage")):
            chosen = _pick_by_keywords(("no", "non", "nein", "false"))
            if chosen is not None:
                return chosen

        # 5. Diplôme / Éducation -> Master / Engineering
        if any(w in q for w in ("degree", "education", "diplôme", "diplome", "study", "level of")):
            chosen = _pick_by_keywords(("master", "msc", "bac+5", "engineer", "graduate", "bachelor"))
            if chosen is not None:
                return chosen

        # 6. Questions booléennes standard (autorisation de travail, mobilité, présentiel) -> Yes
        chosen = _pick_by_keywords(("yes", "oui", "ja", "true"))
        if chosen is not None:
            return chosen

        # 7. Fallback sûr : ne JAMAIS choisir 'None' / 'No' / 'Non' par défaut
        for val, lbl in valid_opts:
            if lbl.strip().lower() not in ("none", "no", "non", "nein", "aucun", "gar nicht", "0"):
                return val
        return valid_opts[0][0]

    @staticmethod
    def _cv_matches_text(expected_filename: str, ui_text: str) -> bool:
        """
        Vérifie si le texte UI LinkedIn correspond exactement au CV attendu
        (en tenant compte du préfixe commun CV_Badroudine_Bacar_ et des troncatures '...').
        """
        stem = os.path.splitext(os.path.basename(expected_filename or ""))[0].lower().strip()
        if not stem:
            return True
        ui = (ui_text or "").lower()

        if re.search(re.escape(stem) + r"(?:\.pdf|[^a-z0-9_-]|$)", ui):
            return True

        # Gestion des noms longs tronqués par LinkedIn (ex: cv_badroudine_bacar_chapters_g...)
        for tok in re.findall(r"([a-z0-9_-]{22,})(?:\.\.\.|…)", ui):
            if stem.startswith(tok):
                return True
        return False

    def _select_cv_card(self, container, expected_cv_base: str) -> bool:
        """Sélectionne explicitement la carte/radio correspondant au CV cible dans la modale."""
        if not expected_cv_base:
            return False
        try:
            cards = container.locator(
                ".jobs-document-upload-redesign-card__container, div[class*='document-upload'], label, fieldset div"
            ).all()
            for card in cards:
                try:
                    inputs = card.locator("input[type='radio'], input[type='checkbox']")
                    if inputs.count() != 1:
                        continue
                    ctxt = (card.inner_text() or "").lower()
                    if self._cv_matches_text(expected_cv_base, ctxt):
                        r_btn = inputs.first
                        if not r_btn.is_checked():
                            card.click(force=True, timeout=2000)
                            try:
                                r_btn.check(force=True)
                            except Exception:
                                pass
                        print(f"      ✅ CV cible vérifié & sélectionné : {expected_cv_base}")
                        return True
                except Exception:
                    continue
        except Exception:
            pass
        return False

    def submit_easy_apply(
        self,
        job_info: Dict[str, Any],
        cv_pdf_path: str,
        cover_letter_pdf_path: Optional[str] = None,
        dry_run: bool = False,
        screenshots_dir: Optional[str] = None,
        qa_solver: Optional[Any] = None,
        batch_choice_resolver: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Exécute le workflow complet 'Candidature simplifiée' :
        - Clique sur le bouton Easy Apply
        - Rapproche les champs obligatoires (Téléphone, Expérience, Choix booléens)
        - Uploade les documents PDF (CV / Lettre)
        - Capture l'écran pré-envoi
        - Soumet la candidature
        """
        if not self.page:
            return {"success": False, "error": "Navigateur non initialisé"}

        screenshots_dir = screenshots_dir or str(
            Path(__file__).resolve().parent.parent.parent / "output" / "screenshots"
        )
        Path(screenshots_dir).mkdir(parents=True, exist_ok=True)

        job_id = job_info.get("id", "unknown")
        company = job_info.get("company", "Entreprise")
        title = job_info.get("title", "Poste")

        print(f"\n🚀 [Easy Apply] Démarrage de la postulation pour {company} — {title}")

        # 0. Nettoyage préventif de toute modale / <dialog open> résiduelle qui bloquerait le clic
        try:
            if self.page.locator("dialog[open], [data-testid='dialog']").count() > 0:
                print("   🧹 [Nettoyage] Modale résiduelle détectée avant clic Easy Apply -> fermeture...")
                self._dismiss_modal()
                time.sleep(0.5)
        except Exception:
            pass

        # 1. Détection du bouton Candidature Simplifiée
        apply_btn_selectors = [
            "button.jobs-apply-button",
            "button:has-text('Candidature simplifiée')",
            "button:has-text('Easy Apply')",
            ".jobs-apply-button--top-card button",
        ]

        apply_btn = None
        for sel in apply_btn_selectors:
            b = self.page.locator(sel).first
            if b.is_visible():
                apply_btn = b
                break

        if not apply_btn:
            print("❌ [Easy Apply] Aucun bouton 'Candidature simplifiée' trouvé sur cette page.")
            return {"success": False, "error": "Bouton Easy Apply introuvable"}

        # Clic sécurisé avec délai humain et reprise anti-<dialog> intercepteur (zéro crash TimeoutError)
        try:
            bbox = apply_btn.bounding_box()
            if bbox:
                self.human_mouse_move(bbox["x"] + bbox["width"] / 2, bbox["y"] + bbox["height"] / 2)
            apply_btn.click(timeout=8000)
        except Exception as click_err:
            print(f"   ⚠️ [Reprise Clic Easy Apply] Modale/overlay intercepteur détecté ({str(click_err)[:80]}). Fermeture forcée et nouvel essai...")
            self._dismiss_modal()
            time.sleep(0.8)
            try:
                apply_btn.click(timeout=6000, force=True)
            except Exception as click_err2:
                print(f"   ❌ [Easy Apply] Impossible de cliquer sur Candidature simplifiée : {str(click_err2)[:100]}")
                return {
                    "success": False,
                    "status": "action_manuelle_requise",
                    "error": "Bouton Easy Apply bloqué par une boîte de dialogue LinkedIn",
                }
        self.human_delay(2, 3)

        # 2. Gestion de la modale multi-étapes (support balise <dialog> HTML5 et conteneurs classiques)
        modal = None
        for sel in ["dialog", "div.jobs-easy-apply-modal", "[data-test-modal]", ".artdeco-modal", "div[role='dialog']:visible"]:
            m = self.page.locator(sel).first
            try:
                if m.is_visible():
                    modal = m
                    break
                m.wait_for(state="visible", timeout=3000)
                modal = m
                break
            except Exception:
                continue

        if not modal or not modal.is_visible():
            print("⚠️ [Easy Apply] La modale de candidature ne s'est pas affichée.")
            return {"success": False, "error": "Modale non affichée"}

        max_steps = 9
        current_step = 0
        screenshot_path = None

        while current_step < max_steps:
            current_step += 1
            print(f"   👉 [Étape {current_step}] Analyse des champs requis...")
            self.human_delay(1.5, 2.5)

            # A. Téléphone
            phone_inputs = (modal or self.page).locator("input[id*='phoneNumber'], input[type='tel']").all()
            for p_in in phone_inputs:
                if p_in.is_visible():
                    val = p_in.input_value()
                    if not val or len(val) < 8:
                        p_in.fill(self.phone_number)
                        print(f"      📞 Téléphone rempli : {self.phone_number}")

            # B. Localisation (Ville / Commune obligatoire)
            city_inputs = (modal or self.page).locator(
                "input[id*='city' i], input[name*='city' i], input[placeholder*='ville' i], input[placeholder*='city' i], input[aria-label*='city' i], input[aria-label*='ville' i]"
            ).all()
            import re as _re
            raw_loc = _re.sub(r"\(.*?\)", "", str(job_info.get("location", ""))).strip()
            inferred_city = raw_loc.split(",")[0].strip() if raw_loc else "Zurich"
            if not inferred_city or len(inferred_city) < 2:
                inferred_city = "Zurich"

            for c_in in city_inputs:
                try:
                    if c_in.is_visible() and not c_in.input_value():
                        c_in.fill(inferred_city)
                        time.sleep(0.8)
                        opt = self.page.locator("div[role='option'], .basic-typeahead__selectable-list li, [class*='typeahead-result']").first
                        if opt.is_visible(timeout=1500):
                            opt.click()
                            print(f"      📍 Ville renseignée : {inferred_city}")
                except Exception:
                    pass

            # C. Lettre de motivation / Cover Note (textarea)
            offer_is_fr = detect_offer_language(title, "") == "fr"
            textareas = (modal or self.page).locator("textarea").all()
            for ta in textareas:
                try:
                    if ta.is_visible() and not ta.input_value():
                        if offer_is_fr:
                            snippet = (
                                f"Madame, Monsieur,\n\n"
                                f"Élève-ingénieur en dernière année à l'EILCO (spécialité IA & Machine Learning, TOEIC 905 C1), "
                                f"je souhaite vivement rejoindre {company} pour mon stage de fin d'études de 6 mois dès mars 2027. "
                                f"Mon expérience en Computer Vision, pipelines RAG et déploiement FastAPI/Docker correspond directement à vos besoins.\n\n"
                                f"Cordialement,\n{self.candidate_name} ({self.phone_number})"
                            )
                        else:
                            snippet = (
                                f"Dear Hiring Team at {company},\n\n"
                                f"As a final-year MSc AI & Software Engineering student at EILCO (EU Citizen, no visa sponsorship required, TOEIC 905/990 C1), "
                                f"I am applying for the {title} internship starting March 2027 (6 months). "
                                f"My hands-on experience building PyTorch Computer Vision models, RAG/LLM pipelines, and FastAPI/Docker microservices aligns directly with your team.\n\n"
                                f"Best regards,\n{self.candidate_name} ({self.phone_number})"
                            )
                        ta.fill(snippet)
                        print("      ✍️ Note de motivation insérée dans le champ dédié.")
                except Exception:
                    pass

            # D. Upload du CV ou de la Lettre PDF + Vérification stricte de sélection radio
            # Scroll automatique jusqu'à la section CV dans la modale si plusieurs anciens CV sont empilés
            try:
                resume_hdr = (modal or self.page).locator(
                    "h3:has-text('Resume'), h3:has-text('CV'), h3:has-text('Lebenslauf'), button:has-text('Importer un CV'), button:has-text('Upload resume')"
                ).first
                if resume_hdr.count() > 0:
                    resume_hdr.scroll_into_view_if_needed(timeout=1500)
            except Exception:
                pass
            file_inputs = (modal or self.page).locator("input[type='file']").all()
            if not file_inputs:
                file_inputs = self.page.locator("dialog input[type='file'], .artdeco-modal input[type='file'], input[type='file']").all()
            expected_cv_base = os.path.basename(cv_pdf_path) if cv_pdf_path else ""
            cv_handled_via_fc = False

            def _try_upload_via_filechooser(target_path: str) -> bool:
                t_base_local = os.path.basename(target_path)
                try:
                    m_txt_low = (modal or self.page).inner_text().lower()
                    if self._cv_matches_text(t_base_local, m_txt_low):
                        return True
                    if any(w in m_txt_low for w in ("resume", "importer un cv", "upload resume", "téléversez", "cv", "lebenslauf")):
                        up_btn = (modal or self.page).locator(
                            "button:has-text('Importer un CV'), label:has-text('Importer un CV'), button:has-text('Upload resume'), label:has-text('Upload resume'), button[aria-label*='resume' i], button[aria-label*='cv' i]"
                        ).first
                        if up_btn.count() > 0 and up_btn.is_visible():
                            with self.page.expect_file_chooser(timeout=4000) as fc_info:
                                up_btn.click(timeout=3000)
                            fc_info.value.set_files(target_path)
                            print(f"      📎 Upload via FileChooser : {t_base_local}...")
                            for _ in range(16):
                                time.sleep(0.5)
                                if self._cv_matches_text(t_base_local, (modal or self.page).inner_text()):
                                    self._select_cv_card(modal or self.page, t_base_local)
                                    return True
                except Exception:
                    pass
                return False

            # Fallback FileChooser si LinkedIn masque l'<input type='file'> derrière un bouton 'Importer un CV' / 'Upload resume'
            if not file_inputs and cv_pdf_path and os.path.exists(cv_pdf_path):
                cv_handled_via_fc = _try_upload_via_filechooser(cv_pdf_path)

            for f_in in file_inputs:
                try:
                    p_text = (f_in.locator("xpath=..").inner_text() or "").lower()
                    aria = (f_in.get_attribute("aria-label") or "").lower()
                    combined_info = f"{p_text} {aria}"

                    if any(w in combined_info for w in ("lettre", "cover", "motivation")):
                        target_file = cover_letter_pdf_path if (cover_letter_pdf_path and os.path.exists(cover_letter_pdf_path)) else cv_pdf_path
                    else:
                        target_file = cv_pdf_path if (cv_pdf_path and os.path.exists(cv_pdf_path)) else cover_letter_pdf_path

                    if target_file and os.path.exists(target_file):
                        if target_file == cv_pdf_path and cv_handled_via_fc:
                            continue
                        t_base = os.path.basename(target_file)
                        already_present = False
                        try:
                            modal_txt = (modal or self.page).inner_text()
                            already_present = self._cv_matches_text(t_base, modal_txt)
                        except Exception:
                            pass

                        if not already_present:
                            f_in.set_input_files(target_file)
                            print(f"      📎 Upload du PDF en cours : {t_base}...")
                            # Attente active jusqu'à 8s que LinkedIn affiche la nouvelle carte PDF
                            for _ in range(16):
                                time.sleep(0.5)
                                try:
                                    if self._cv_matches_text(t_base, (modal or self.page).inner_text()):
                                        already_present = True
                                        break
                                except Exception:
                                    pass
                            if not already_present and target_file == cv_pdf_path:
                                _try_upload_via_filechooser(target_file)

                        # Sélection explicite du bouton radio correspondant au CV cible
                        if target_file == cv_pdf_path:
                            self._select_cv_card(modal or self.page, t_base)
                        self.human_delay(0.8, 1.5)
                except Exception as up_err:
                    print(f"      ⚠️ Note upload: {up_err}")

            # C. Champs texte & numériques (Expérience, Disponibilité Mars 2027, Visa UE, LinkedIn/GitHub, Salaire + Fallback Q&A IA)
            custom_answers = job_info.get("custom_application_answers") or {}
            llm_qa_calls = 0
            num_inputs = (modal or self.page).locator("input[type='text'], input[type='number'], input[type='url'], input[type='date'], textarea").all()
            for n_in in num_inputs:
                try:
                    if not n_in.is_visible() or n_in.input_value():
                        continue
                    lbl = (n_in.get_attribute("aria-label") or "").lower()
                    in_type = (n_in.get_attribute("type") or "text").lower()
                    parent_text = (n_in.locator("xpath=..").inner_text() or "").lower()
                    combined_label = f"{lbl} {parent_text}".strip()

                    if any(skip in combined_label for skip in ("phone", "téléphone", "email", "first name", "last name", "prénom", "nom de famille")):
                        continue

                    if "years" in combined_label or "années" in combined_label or "expérience" in combined_label:
                        n_in.fill("2")
                        print("      ⏳ Années d'expérience renseignées : 2")
                    elif "gpa" in combined_label or "moyenne" in combined_label:
                        n_in.fill("4.0")
                    elif "linkedin" in combined_label:
                        n_in.fill("https://www.linkedin.com/in/badroudine-bacar/")
                    elif any(w in combined_label for w in ("github", "portfolio", "website", "site web")):
                        n_in.fill("https://github.com/Badrouuu")
                    elif any(w in combined_label for w in ("start date", "availability", "disponib", "when can you start", "date de début")):
                        if in_type == "date":
                            n_in.fill("2027-03-01")
                        elif any(d in combined_label for d in ("dd/mm", "jj/mm", "mm/dd")):
                            n_in.fill("01/03/2027")
                        else:
                            n_in.fill(custom_answers.get("availability", "March 2027 (6-month end-of-studies internship)"))
                    elif any(w in combined_label for w in ("visa", "work authorization", "citizenship", "nationalit")):
                        n_in.fill(custom_answers.get("visa_status", "French / EU citizen - no visa sponsorship required."))
                    elif any(w in combined_label for w in ("salary", "compensation", "rémunération", "salaire", "stipend", "gross", "allowance")):
                        n_in.fill("1500")
                        print("      💶 Rémunération / stipend renseigné : 1500")
                    elif any(w in combined_label for w in ("city", "ville")) and "code" not in combined_label:
                        n_in.fill("Calais, France")
                    elif qa_solver is not None and llm_qa_calls < 4 and len(combined_label) >= 6:
                        q_clean = combined_label.splitlines()[0][:180]
                        ans = qa_solver(
                            question_text=q_clean,
                            job_title=title,
                            company=company,
                            field_type="number" if in_type == "number" else "text",
                        )
                        if ans:
                            n_in.fill(ans)
                            llm_qa_calls += 1
                            print(f"      🧠 [Q&A IA] '{q_clean[:45]}' -> {ans[:55]}")
                except Exception:
                    pass

            # D. Option 2 + Option 3 : Lecture réelle des Radios & Checkboxes -> 1 seul appel LLM JSON par écran + Garde-fou UNSURE
            def _extract_input_label(inp_elem) -> str:
                inp_id = inp_elem.get_attribute("id") or ""
                if inp_id:
                    try:
                        lbl_e = (modal or self.page).locator(f"label[for='{inp_id}']").first
                        if lbl_e.count() > 0:
                            t_lbl = (lbl_e.inner_text() or "").strip()
                            if t_lbl:
                                return t_lbl
                    except Exception:
                        pass
                try:
                    p_el = inp_elem.locator("xpath=ancestor::label[1] | xpath=following-sibling::label[1] | xpath=..").first
                    if p_el.count() > 0:
                        t_p = (p_el.inner_text() or "").strip()
                        if t_p:
                            return t_p
                except Exception:
                    pass
                return (inp_elem.get_attribute("value") or inp_elem.get_attribute("aria-label") or "").strip()

            def _extract_group_question(first_elem) -> str:
                for q_sel in [
                    "xpath=ancestor::fieldset[1]//legend",
                    "xpath=ancestor::div[contains(@class,'fb-dash-form-element')][1]//label",
                    "xpath=ancestor::div[contains(@class,'fb-form-element')][1]//label",
                    "xpath=ancestor::div[contains(@class,'form-element')][1]//legend",
                    "xpath=ancestor::fieldset[1]",
                ]:
                    try:
                        q_cand = first_elem.locator(q_sel).first
                        if q_cand.count() > 0:
                            qt = (q_cand.inner_text() or "").strip()
                            if qt:
                                return qt.splitlines()[0][:240]
                    except Exception:
                        pass
                return ""

            def _click_and_check(elem):
                t_id = elem.get_attribute("id") or ""
                clicked = False
                if t_id:
                    lbl_click = (modal or self.page).locator(f"label[for='{t_id}']").first
                    if lbl_click.count() > 0 and lbl_click.is_visible():
                        try:
                            lbl_click.scroll_into_view_if_needed(timeout=1000)
                            lbl_click.click(force=True, timeout=2000)
                            clicked = True
                        except Exception:
                            pass
                if not clicked:
                    try:
                        elem.click(force=True, timeout=2000)
                    except Exception:
                        pass
                try:
                    elem.check(force=True)
                except Exception:
                    pass
                try:
                    elem.evaluate("""el => {
                        el.checked = true;
                        el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: window }));
                        el.dispatchEvent(new Event('input', { bubbles: true }));
                        el.dispatchEvent(new Event('change', { bubbles: true }));
                    }""")
                except Exception:
                    pass

            batch_questions: List[Dict[str, Any]] = []
            radio_meta: Dict[str, Dict[str, Any]] = {}
            checkbox_meta: Dict[str, Dict[str, Any]] = {}

            # 1. Collecte des groupes radio non cochés (hors cartes CV déjà gérées)
            all_radios = (modal or self.page).locator("input[type='radio']").all()
            radio_groups: Dict[str, List[Any]] = {}
            for r in all_radios:
                try:
                    if not r.is_visible():
                        continue
                    grp_name = r.get_attribute("name") or "default_group"
                    radio_groups.setdefault(grp_name, []).append(r)
                except Exception:
                    pass

            r_idx = 0
            for grp_name, r_list in radio_groups.items():
                try:
                    if any(r.is_checked() for r in r_list):
                        continue
                    opt_pairs = []
                    for r in r_list:
                        opt_lbl = _extract_input_label(r)
                        if "cv_badroudine_bacar_" in opt_lbl.lower():
                            opt_pairs = []
                            break
                        opt_pairs.append((r, opt_lbl or (r.get_attribute("value") or "")))
                    if not opt_pairs:
                        continue
                    q_text = _extract_group_question(r_list[0]) or f"Radio question {grp_name}"
                    qid = f"r{r_idx}"
                    r_idx += 1
                    batch_questions.append({
                        "id": qid,
                        "type": "radio",
                        "question": q_text,
                        "options": [lbl for _, lbl in opt_pairs],
                    })
                    radio_meta[qid] = {"question": q_text, "pairs": opt_pairs}
                except Exception:
                    continue

            # 2. Collecte des checkboxes non cochées (groupées par fieldset/question, hors 'follow company')
            all_cbs = (modal or self.page).locator("input[type='checkbox']").all()
            cb_groups: Dict[str, List[Tuple[Any, str, bool]]] = {}
            for cb in all_cbs:
                try:
                    if not cb.is_visible() or cb.is_checked():
                        continue
                    cb_id = (cb.get_attribute("id") or "").lower()
                    if "follow-company" in cb_id:
                        continue
                    cb_lbl = _extract_input_label(cb)
                    if not cb_lbl or "suivez " in cb_lbl.lower() or "follow " in cb_lbl.lower():
                        continue
                    q_text = _extract_group_question(cb) or cb_lbl
                    is_req = bool(cb.get_attribute("required") is not None or cb.get_attribute("aria-required") == "true")
                    cb_groups.setdefault(q_text, []).append((cb, cb_lbl, is_req))
                except Exception:
                    continue

            c_idx = 0
            for q_text, cb_list in cb_groups.items():
                qid = f"c{c_idx}"
                c_idx += 1
                batch_questions.append({
                    "id": qid,
                    "type": "checkbox",
                    "question": q_text,
                    "options": [lbl for _, lbl, _ in cb_list],
                })
                checkbox_meta[qid] = {"question": q_text, "items": cb_list}

            # 3. Résolution en 1 seul appel LLM JSON (Option 2) + Garde-fou strict UNSURE (Option 3)
            if batch_questions:
                decisions = (
                    batch_choice_resolver(batch_questions, job_title=title, company=company)
                    if batch_choice_resolver is not None
                    else {}
                )

                # Application des décisions Radio
                for qid, meta in radio_meta.items():
                    q_text = meta["question"]
                    opt_pairs = meta["pairs"]
                    choice = decisions.get(qid)
                    matched_radio = None
                    matched_lbl = ""

                    if isinstance(choice, str) and choice.strip() and choice.strip().upper() != "UNSURE":
                        c_low = choice.strip().lower()
                        for r_elem, o_lbl in opt_pairs:
                            if o_lbl.strip().lower() == c_low or c_low in o_lbl.strip().lower():
                                matched_radio = r_elem
                                matched_lbl = o_lbl
                                break

                    if not matched_radio:
                        # Option 3 : Garde-fou strict — ne JAMAIS deviner ni cliquer r_list[0] au hasard
                        print(f"   🛑 [Garde-fou Option 3] Question radio ambiguë/non résolue : '{q_text[:70]}'. Bascule en action manuelle !")
                        timestamp = time.strftime("%Y%m%d_%H%M%S")
                        clean_comp = "".join(c for c in company if c.isalnum() or c in ('_', '-'))
                        screenshot_path = os.path.join(screenshots_dir, f"linkedin_easyapply_unsure_{clean_comp}_{timestamp}.png")
                        self.page.screenshot(path=screenshot_path, full_page=True)
                        self._dismiss_modal()
                        return {
                            "success": False,
                            "status": "action_manuelle_requise",
                            "screenshot": screenshot_path,
                            "error": f"Question radio ambiguë non cochée par sécurité : {q_text[:90]}",
                        }

                    _click_and_check(matched_radio)
                    print(f"      🧠 [Radio IA] '{q_text[:45]}' -> '{matched_lbl}'")

                # Application des décisions Checkboxes (ne coche QUE ce que le LLM valide)
                for qid, meta in checkbox_meta.items():
                    q_text = meta["question"]
                    cb_items = meta["items"]
                    chosen_list = decisions.get(qid)
                    has_required = any(req for _, _, req in cb_items)

                    is_unsure = (
                        chosen_list is None
                        or (isinstance(chosen_list, list) and any(str(x).strip().upper() == "UNSURE" for x in chosen_list))
                    )
                    if is_unsure:
                        if has_required:
                            print(f"   🛑 [Garde-fou Option 3] Checkbox obligatoire ambiguë : '{q_text[:70]}'. Bascule en action manuelle !")
                            timestamp = time.strftime("%Y%m%d_%H%M%S")
                            clean_comp = "".join(c for c in company if c.isalnum() or c in ('_', '-'))
                            screenshot_path = os.path.join(screenshots_dir, f"linkedin_easyapply_unsure_{clean_comp}_{timestamp}.png")
                            self.page.screenshot(path=screenshot_path, full_page=True)
                            self._dismiss_modal()
                            return {
                                "success": False,
                                "status": "action_manuelle_requise",
                                "screenshot": screenshot_path,
                                "error": f"Checkbox obligatoire ambiguë non cochée par sécurité : {q_text[:90]}",
                            }
                        continue

                    if isinstance(chosen_list, list):
                        chosen_lows = [str(x).strip().lower() for x in chosen_list if str(x).strip()]
                        for cb_elem, cb_lbl, _ in cb_items:
                            lbl_low = cb_lbl.strip().lower()
                            if any(cl == lbl_low or cl in lbl_low for cl in chosen_lows):
                                _click_and_check(cb_elem)
                                print(f"      ☑️ [Checkbox IA] Cochée : '{cb_lbl[:55]}'")

            # E. Listes déroulantes (select) avec sélection sémantique (évite 'English: None')
            selects = (modal or self.page).locator("select").all()
            for sel in selects:
                try:
                    if sel.is_visible():
                        val = sel.input_value()
                        if not val or val == "0" or "select" in val.lower():
                            sel_id = sel.get_attribute("id") or ""
                            q_label = (sel.get_attribute("aria-label") or "").strip()
                            if not q_label and sel_id:
                                lbl_el = (modal or self.page).locator(f"label[for='{sel_id}']").first
                                if lbl_el.count() > 0:
                                    q_label = lbl_el.inner_text().strip()
                            if not q_label:
                                try:
                                    q_label = (sel.locator("xpath=ancestor::div[contains(@class,'fb-dash-form-element') or contains(@class,'form-element')][1]").inner_text() or "").splitlines()[0]
                                except Exception:
                                    pass

                            opt_tuples: List[Tuple[str, str]] = []
                            for opt in sel.locator("option").all():
                                ov = opt.get_attribute("value") or ""
                                ot = (opt.inner_text() or "").strip()
                                opt_tuples.append((ov, ot))

                            chosen_val = self._choose_select_option(q_label, opt_tuples)
                            if chosen_val is not None:
                                sel.select_option(value=chosen_val)
                                print(f"      📋 Liste déroulante remplie : '{chosen_val}' ({q_label[:45]})")
                except Exception:
                    pass

            # F. Détection de l'état final : Bouton "Envoyer la candidature" / "Submit application"
            submit_btn = (modal or self.page).locator(
                "button:has-text('Envoyer la candidature'), button:has-text('Submit application'), button[aria-label='Envoyer la candidature'], button[aria-label='Submit application']"
            ).first

            if submit_btn.is_visible():
                # Garde-fou anti-erreur CV : vérifier sur les radios ET sur le texte de l'écran Récapitulatif (4/4)
                if expected_cv_base:
                    wrong_cv_detected = ""
                    try:
                        checked_radios = (modal or self.page).locator("input[type='radio']:checked").all()
                        for cr in checked_radios:
                            c_txt = ""
                            try:
                                c_txt = (cr.locator("xpath=ancestor::div[contains(@class,'document-upload') or contains(@class,'jobs-document')][1]").inner_text() or "").lower()
                            except Exception:
                                pass
                            if "cv_badroudine_bacar_" in c_txt and not self._cv_matches_text(expected_cv_base, c_txt):
                                wrong_cv_detected = c_txt.splitlines()[0][:45]
                                break

                        if not wrong_cv_detected:
                            review_txt = (modal or self.page).inner_text().lower()
                            cv_mentions = re.findall(r"cv_badroudine_bacar_[a-z0-9_-]+", review_txt)
                            if cv_mentions and not self._cv_matches_text(expected_cv_base, review_txt):
                                wrong_cv_detected = cv_mentions[0]
                    except Exception:
                        pass

                    if wrong_cv_detected:
                        print(f"   🛑 [Garde-fou CV] LinkedIn affiche un ancien CV ({wrong_cv_detected}) au lieu de {expected_cv_base}. Annulation par sécurité !")
                        timestamp = time.strftime("%Y%m%d_%H%M%S")
                        clean_comp = "".join(c for c in company if c.isalnum() or c in ('_', '-'))
                        screenshot_path = os.path.join(screenshots_dir, f"linkedin_easyapply_wrongcv_{clean_comp}_{timestamp}.png")
                        self.page.screenshot(path=screenshot_path, full_page=True)
                        self._dismiss_modal()
                        return {
                            "success": False,
                            "status": "action_manuelle_requise",
                            "screenshot": screenshot_path,
                            "error": f"CV cible non sélectionné sur Easy Apply ({wrong_cv_detected} au lieu de {expected_cv_base})",
                        }

                print("   🎯 Écran final de vérification atteint !")
                # Capture d'écran pré-soumission
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                clean_comp = "".join(c for c in company if c.isalnum() or c in ('_', '-'))
                screenshot_path = os.path.join(screenshots_dir, f"linkedin_easyapply_{clean_comp}_{timestamp}.png")
                self.page.screenshot(path=screenshot_path, full_page=True)
                print(f"   📸 Capture de validation enregistrée : {screenshot_path}")

                if dry_run:
                    print("   🧪 [Dry-Run] Mode simulation actif : Annulation avant clic final.")
                    self._dismiss_modal()
                    return {"success": True, "dry_run": True, "screenshot": screenshot_path}

                # Clic sur le bouton de soumission final
                submit_btn.click()
                self.human_delay(3.0, 5.0)

                # Fermer la boîte de dialogue de confirmation si affichée
                self._dismiss_modal()
                print(f"   ✅ Candidature pour {company} envoyée avec succès sur LinkedIn !")
                return {"success": True, "dry_run": False, "screenshot": screenshot_path}

            # G. Passer à l'étape suivante : "Vérifier" (Review) ou "Suivant" (Next)
            review_btn = (modal or self.page).locator("button:has-text('Vérifier'), button:has-text('Review')").first
            next_btn = (modal or self.page).locator("button:has-text('Suivant'), button:has-text('Next')").first

            if review_btn.is_visible():
                review_btn.click(timeout=5000)
            elif next_btn.is_visible():
                next_btn.click(timeout=5000)
            else:
                print("   ⚠️ Aucun bouton d'avancement visible. Annulation de la modale.")
                self._dismiss_modal()
                return {"success": False, "error": "Blocage modale"}

            self.human_delay(1.5, 2.0)

            # Filet de sécurité : Détection d'erreurs de validation (ex: nombre attendu vs phrase) + arrêt propre sans boucle
            try:
                err_feedback = (modal or self.page).locator(
                    ".artdeco-inline-feedback--error, [data-test-form-element-error-messages], p:has-text('obligatoire'), p:has-text('required')"
                )
                if err_feedback.count() > 0 and err_feedback.first.is_visible():
                    err_msg = (err_feedback.first.inner_text() or "").strip()
                    print(f"      ⚠️ Erreur de validation détectée : {err_msg[:90]}")
                    # Si LinkedIn exige un nombre pur (ex: stipend/salary), extraire uniquement les chiffres
                    if any(w in err_msg.lower() for w in ("number", "decimal", "numeric", "whole", "nombre", "chiffre")):
                        for t_in in (modal or self.page).locator("input[type='text'], input[type='number']").all():
                            try:
                                if t_in.is_visible():
                                    cur_v = (t_in.input_value() or "").strip()
                                    if cur_v and not re.fullmatch(r"\d+(?:[.,]\d+)?", cur_v):
                                        m_num = re.search(r"\d+", cur_v)
                                        if m_num:
                                            t_in.fill(m_num.group(0))
                                            print(f"      🔢 Champ corrigé en nombre pur : {m_num.group(0)}")
                            except Exception:
                                pass
                        self.human_delay(0.8, 1.2)
                        if review_btn.is_visible():
                            review_btn.click(timeout=5000)
                        elif next_btn.is_visible():
                            next_btn.click(timeout=5000)
                        self.human_delay(1.2, 1.8)

                    # Si une erreur bloque toujours après 1 tentative -> arrêt propre vers #actions-manuelles (zéro boucle/blocage)
                    if err_feedback.count() > 0 and err_feedback.first.is_visible():
                        still_err = (err_feedback.first.inner_text() or err_msg).strip()[:100]
                        print(f"   🛑 [Garde-fou Validation] Formulaire bloqué ({still_err}). Bascule propre en action manuelle !")
                        timestamp = time.strftime("%Y%m%d_%H%M%S")
                        clean_comp = "".join(c for c in company if c.isalnum() or c in ('_', '-'))
                        screenshot_path = os.path.join(screenshots_dir, f"linkedin_easyapply_validation_{clean_comp}_{timestamp}.png")
                        self.page.screenshot(path=screenshot_path, full_page=True)
                        self._dismiss_modal()
                        return {
                            "success": False,
                            "status": "action_manuelle_requise",
                            "screenshot": screenshot_path,
                            "error": f"Erreur de validation Easy Apply : {still_err}",
                        }
            except Exception:
                pass

        self._dismiss_modal()
        return {"success": False, "error": "Nombre maximal d'étapes atteint"}

    def _dismiss_modal(self):
        """Ferme proprement toute modale ou <dialog open> résiduelle sur LinkedIn."""
        if not self.page:
            return
        try:
            for _ in range(2):
                close_btn = self.page.locator(
                    "dialog button[aria-label='Ignorer'], dialog button[aria-label='Dismiss'], "
                    "dialog button[aria-label='Fermer'], dialog button[aria-label='Close'], "
                    "dialog button:has-text('Terminé'), dialog button:has-text('Done'), "
                    "button[aria-label='Ignorer'], button[aria-label='Dismiss'], "
                    "button[aria-label='Fermer'], button.artdeco-modal__dismiss, [data-test-modal-close-btn]"
                ).first
                if close_btn.count() > 0 and close_btn.is_visible():
                    close_btn.click(timeout=2500, force=True)
                    time.sleep(0.6)
                    # Confirmer l'abandon si demandé
                    discard_btn = self.page.locator(
                        "button[data-control-name='discard_application_confirm_btn'], button:has-text('Abandonner'), button:has-text('Discard'), [data-test-dialog-primary-btn]"
                    ).first
                    if discard_btn.count() > 0 and discard_btn.is_visible():
                        discard_btn.click(timeout=2500, force=True)
                        time.sleep(0.5)
                else:
                    break

            # Si un <dialog open> persiste malgré tout, touche Échap + fermeture DOM native
            if self.page.locator("dialog[open], [data-testid='dialog']").count() > 0:
                try:
                    self.page.keyboard.press("Escape")
                    time.sleep(0.4)
                except Exception:
                    pass
                try:
                    self.page.evaluate("""() => {
                        document.querySelectorAll('dialog[open]').forEach(d => {
                            try { d.close(); } catch (e) { d.removeAttribute('open'); }
                        });
                    }""")
                except Exception:
                    pass
        except Exception:
            pass

    def close(self):
        """Ferme proprement la session Playwright."""
        if self.context:
            try:
                self.context.close()
            except Exception:
                pass
        if self._playwright:
            try:
                self._playwright.stop()
            except Exception:
                pass
        print("🛑 [Playwright] Session arrêtée.")
