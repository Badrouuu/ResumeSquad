"use client";

import React, { useEffect, useMemo, useState } from "react";

type BoardCategory =
  | "all"
  | "startups"
  | "countries"
  | "ats_xray"
  | "research"
  | "tech_eu";

type PriorityLevel = "p1" | "p2" | "p3";

interface AbroadJobBoard {
  id: string;
  name: string;
  category: Exclude<BoardCategory, "all">;
  region: string;
  priority: PriorityLevel;
  recommendedCv: string;
  whyItWorks: string;
  tip: string;
  primaryUrl: string;
  primaryLabel: string;
  secondaryUrl?: string;
  secondaryLabel?: string;
  tags: string[];
}

const ABROAD_JOB_BOARDS: AbroadJobBoard[] = [
  // =========================================================================
  // 1. STARTUPS & CONTACT DIRECT FONDATEURS (MEILLEUR TAUX DE RÉPONSE)
  // =========================================================================
  {
    id: "wellfound",
    name: "Wellfound (ex-AngelList)",
    category: "startups",
    region: "Europe & Remote EU",
    priority: "p1",
    recommendedCv: "Software / Full-Stack EN ou AI/ML EN",
    whyItWorks:
      "Contact direct avec les co-fondateurs ou CTO, très peu de filtres RH automatisés. Tes projets GitHub (Next.js, Python, Playwright, LLM) font mouche.",
    tip: "Filtre Role: Engineering / AI, Job Type: Internship, Location: Europe. Réponds en 5 lignes max avec liens GitHub.",
    primaryUrl: "https://wellfound.com/jobs",
    primaryLabel: "Ouvrir Wellfound Jobs",
    secondaryUrl: "https://wellfound.com/role/r/software-engineer",
    secondaryLabel: "Software / AI",
    tags: ["startups", "founders", "direct", "europe", "remote", "ai", "fullstack"],
  },
  {
    id: "yc-workatastartup",
    name: "YC — Work at a Startup",
    category: "startups",
    region: "Europe / Remote / US",
    priority: "p1",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "Startups financées par Y Combinator qui recrutent des profils 'high agency' et jugent sur les repos GitHub plutôt que le prestige de l'école.",
    tip: "Crée ton profil 1 fois, active 'Internship' et envoie un message court aux startups européennes (Londres, Berlin, Paris/EU remote, Amsterdam).",
    primaryUrl: "https://www.workatastartup.com/jobs?jobType=intern",
    primaryLabel: "Stages YC Intern",
    secondaryUrl: "https://www.ycombinator.com/jobs/role/software-engineer",
    secondaryLabel: "YC Directory",
    tags: ["yc", "startups", "ai", "agents", "founders", "intern"],
  },
  {
    id: "eu-startups",
    name: "EU-Startups Job Board",
    category: "startups",
    region: "Union Européenne",
    priority: "p1",
    recommendedCv: "Software / Full-Stack EN",
    whyItWorks:
      "100 % startups européennes (Berlin, Munich, Amsterdam, Barcelone, Lisbonne, Stockholm). Beaucoup moins saturé que LinkedIn.",
    tip: "Cherche 'Intern' puis 'AI' ou 'Software' — vérifie souvent l'email direct du fondateur en bas d'annonce.",
    primaryUrl: "https://www.eu-startups.com/job-board/?search_keywords=intern",
    primaryLabel: "Offres Intern EU",
    secondaryUrl: "https://www.eu-startups.com/job-board/?search_keywords=AI",
    secondaryLabel: "Offres AI EU",
    tags: ["startups", "europe", "berlin", "amsterdam", "barcelona", "intern"],
  },
  {
    id: "thehub-nordics",
    name: "The Hub (Startups Nordics)",
    category: "startups",
    region: "Danemark, Suède, Finlande, Norvège",
    priority: "p1",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "Plateforme n°1 des startups tech en Scandinavie. Environnement 100 % anglophone et gros écosystème IA/SaaS (Copenhague, Stockholm, Helsinki).",
    tip: "Les stages nordiques apprécient les profils autonomes qui citent leurs projets déployés. Pas de visa requis en tant que citoyen UE.",
    primaryUrl:
      "https://thehub.io/jobs?positionTypes=5b8e46b3853f039706b6ea74&roles=backend,frontend,fullstack,data,machine-learning",
    primaryLabel: "Stages Tech Nordics",
    secondaryUrl: "https://thehub.io/jobs?search=AI+intern",
    secondaryLabel: "Recherche AI Intern",
    tags: ["nordics", "sweden", "denmark", "finland", "norway", "startups", "english"],
  },
  {
    id: "startupjobs-eu",
    name: "StartupJobs.com",
    category: "startups",
    region: "Europe & Remote",
    priority: "p2",
    recommendedCv: "Software / Full-Stack EN",
    whyItWorks:
      "Agrège des startups tech hors LinkedIn avec filtrage par stack (Python, TypeScript, Next.js, AI).",
    tip: "Trie par date de publication (< 7 jours) pour arriver dans les 10 premiers candidats.",
    primaryUrl: "https://startup.jobs/?q=intern&remote=true",
    primaryLabel: "Stages Remote/EU",
    tags: ["startups", "remote", "python", "typescript"],
  },

  // =========================================================================
  // 2. X-RAY ATS DIRECT (CONTOURNE LINKEDIN — OFFRES FRAÎCHES < 7 JOURS)
  // =========================================================================
  {
    id: "xray-greenhouse",
    name: "X-Ray Greenhouse (ATS Direct)",
    category: "ats_xray",
    region: "Europe (7 derniers jours)",
    priority: "p1",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "Affiche les offres publiées directement sur Greenhouse cette semaine (scale-ups & unicorns IA) sans passer par le bruit LinkedIn.",
    tip: "Postule sur le formulaire natif Greenhouse et ajoute ta Cover Letter PDF si le champ existe.",
    primaryUrl:
      "https://www.google.com/search?q=site%3Aboards.greenhouse.io+%28%22AI%22+OR+%22Machine+Learning%22+OR+%22Software%22+OR+%22Full+Stack%22%29+%28%22Intern%22+OR+%22Internship%22%29+%28Europe+OR+Berlin+OR+Munich+OR+Amsterdam+OR+Zurich+OR+Brussels+OR+Luxembourg+OR+Barcelona+OR+London+OR+Dublin%29&tbs=qdr%3Aw",
    primaryLabel: "Greenhouse (7 jours)",
    secondaryUrl:
      "https://www.google.com/search?q=site%3Ajob-boards.greenhouse.io+%28%22AI%22+OR+%22Machine+Learning%22+OR+%22Software%22%29+%22Intern%22+%28Europe+OR+Germany+OR+Netherlands+OR+Switzerland+OR+Belgium+OR+Spain%29&tbs=qdr%3Aw",
    secondaryLabel: "job-boards.greenhouse",
    tags: ["ats", "greenhouse", "xray", "google", "fresh", "europe"],
  },
  {
    id: "xray-ashby",
    name: "X-Ray Ashby (Startups IA 2025-2026)",
    category: "ats_xray",
    region: "Europe (7 derniers jours)",
    priority: "p1",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "Ashby est devenu l'ATS favori des meilleures startups IA modernes (agents LLM, infra, dev tools). Concurrence beaucoup plus faible.",
    tip: "Presque toutes les boîtes sur Ashby ont des équipes techniques petites : colle l'offre dans ResumeSquad pour un CV ultra ciblé.",
    primaryUrl:
      "https://www.google.com/search?q=site%3Ajobs.ashbyhq.com+%28%22Intern%22+OR+%22Internship%22%29+%28%22AI%22+OR+%22Engineer%22+OR+%22Developer%22+OR+%22Machine+Learning%22%29+%28Europe+OR+Berlin+OR+Munich+OR+Amsterdam+OR+London+OR+Zurich+OR+Brussels+OR+Remote%29&tbs=qdr%3Aw",
    primaryLabel: "Ashby (7 jours)",
    secondaryUrl:
      "https://www.google.com/search?q=site%3Ajobs.ashbyhq.com+%22Intern%22+%28Europe+OR+EU+OR+CET%29&tbs=qdr%3Am",
    secondaryLabel: "Ashby (30 jours)",
    tags: ["ats", "ashby", "ai", "startups", "xray", "google"],
  },
  {
    id: "xray-lever",
    name: "X-Ray Lever (Scale-ups Tech)",
    category: "ats_xray",
    region: "Europe (7 derniers jours)",
    priority: "p1",
    recommendedCv: "Software / Full-Stack EN",
    whyItWorks:
      "Formulaires Lever très rapides à remplir (1 seule page, pas de création de compte) et beaucoup de scale-ups SaaS/IA européennes.",
    tip: "Vérifie bien l'option 24h ou 7j dans Outils Google pour tomber sur les postes tout juste ouverts.",
    primaryUrl:
      "https://www.google.com/search?q=site%3Ajobs.lever.co+%28%22Intern%22+OR+%22Internship%22%29+%28%22AI%22+OR+%22Machine+Learning%22+OR+%22Software%22+OR+%22Full+Stack%22+OR+%22Data%22%29+%28Europe+OR+Germany+OR+Netherlands+OR+Switzerland+OR+Belgium+OR+Luxembourg+OR+Spain+OR+UK%29&tbs=qdr%3Aw",
    primaryLabel: "Lever (7 jours)",
    tags: ["ats", "lever", "xray", "google", "scaleups"],
  },
  {
    id: "xray-smartrecruiters-workable",
    name: "X-Ray Workable & SmartRecruiters",
    category: "ats_xray",
    region: "Europe (7 derniers jours)",
    priority: "p2",
    recommendedCv: "Data / MLOps EN",
    whyItWorks:
      "Couvre les PME tech européennes (Workable) et les grands groupes européens industriels/auto/fintech (SmartRecruiters : Bosch, Visa, etc.).",
    tip: "Très efficace pour les stages 6 mois (Master's Thesis / PFE) en Allemagne, Belgique, Pays-Bas et Suisse.",
    primaryUrl:
      "https://www.google.com/search?q=%28site%3Aapply.workable.com+OR+site%3Ajobs.smartrecruiters.com%29+%28%22Intern%22+OR+%22Internship%22+OR+%22Master+Thesis%22%29+%28%22AI%22+OR+%22Machine+Learning%22+OR+%22Software%22+OR+%22Data%22%29+%28Germany+OR+Netherlands+OR+Belgium+OR+Luxembourg+OR+Switzerland+OR+Spain%29&tbs=qdr%3Aw",
    primaryLabel: "Workable & SmartRecruiters (7j)",
    tags: ["ats", "workable", "smartrecruiters", "xray", "thesis", "pfe"],
  },

  // =========================================================================
  // 3. PORTAILS LOCAUX PAR PAYS CIBLES (HORS FRANCE — MOINS DE CONCURRENCE)
  // =========================================================================
  {
    id: "moovijob-lux",
    name: "Moovijob.com (Luxembourg)",
    category: "countries",
    region: "Luxembourg (FR & EN)",
    priority: "p1",
    recommendedCv: "IA / Full-Stack FR ou AI/ML EN",
    whyItWorks:
      "Portail n°1 au Luxembourg. Enorme volume de stages PFE 6 mois rémunérés (banques, fintech, conseil tech, Big 4, startups), francophones et anglophones.",
    tip: "Le Luxembourg est à ~3h30 de Calais, stages PFE 6 mois très bien payés (~1500-2000€/mois) et fort taux de pré-embauche.",
    primaryUrl:
      "https://www.moovijob.com/offres-emploi/emplois-luxembourg?q=stage+informatique+OR+data+OR+IA&contractTypes=INTERNSHIP",
    primaryLabel: "Stages Tech Luxembourg",
    secondaryUrl: "https://www.moovijob.com/offres-emploi/emplois-luxembourg?q=internship+AI+OR+software",
    secondaryLabel: "Internships EN Lux",
    tags: ["luxembourg", "francophone", "pfe", "benelux", "fintech", "paid"],
  },
  {
    id: "magnet-nl",
    name: "Magnet.me (Pays-Bas & Benelux)",
    category: "countries",
    region: "Pays-Bas, Belgique",
    priority: "p1",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "La plateforme de référence aux Pays-Bas pour les 'Graduation Internships' (équivalent exact du PFE 6 mois !). Très anglophone.",
    tip: "Cherche 'Graduation Internship' ou 'Master Thesis Internship' à Amsterdam, Eindhoven, Utrecht, Rotterdam — quasiment tout est en anglais.",
    primaryUrl: "https://magnet.me/en-GB/internships?q=artificial+intelligence+software",
    primaryLabel: "Graduation Internships NL",
    tags: ["netherlands", "amsterdam", "eindhoven", "benelux", "graduation", "pfe"],
  },
  {
    id: "ictjob-be",
    name: "ICTJob.be (Belgique Tech)",
    category: "countries",
    region: "Belgique (Bruxelles, Gand, Louvain, Liège)",
    priority: "p1",
    recommendedCv: "Software / Full-Stack EN ou FR",
    whyItWorks:
      "Site spécialisé 100 % IT en Belgique. Bruxelles est à moins de 2h de Calais et accueille énormément d'équipes tech anglophones & francophones.",
    tip: "Combine 'Stage' (Wallonie/Bruxelles) et 'Internship' (Flandre/Bruxelles). Vérifie bien si c'est rémunéré (en Belgique certains stages sont non payés, demande vite).",
    primaryUrl: "https://www.ictjob.be/en/search-it-jobs?keywords=internship",
    primaryLabel: "IT Internships Belgique",
    secondaryUrl: "https://www.ictjob.be/fr/chercher-emploi-it?keywords=stage",
    secondaryLabel: "Stages IT FR Belgique",
    tags: ["belgium", "brussels", "bruxelles", "calais", "it", "dev"],
  },
  {
    id: "swissdevjobs",
    name: "SwissDevJobs & Jobup.ch",
    category: "countries",
    region: "Suisse (Zurich, Lausanne, Genève, Bâle)",
    priority: "p1",
    recommendedCv: "AI / ML / MLOps EN ou FR",
    whyItWorks:
      "SwissDevJobs affiche les salaires et le stack exact. En Suisse, les stages ingénieurs sont très bien rémunérés (2500 à 4000+ CHF/mois) et ouverts aux citoyens UE.",
    tip: "Cible Zurich/Bâle en anglais (AI/ML) et Genève/Lausanne/EPFL en français ou anglais sur Jobup.ch.",
    primaryUrl: "https://swissdevjobs.ch/jobs/all/all/Intern",
    primaryLabel: "SwissDevJobs Intern",
    secondaryUrl: "https://www.jobup.ch/fr/emplois/?term=stage+informatique+IA",
    secondaryLabel: "Jobup.ch (Romandie)",
    tags: ["switzerland", "suisse", "zurich", "geneva", "lausanne", "paid"],
  },
  {
    id: "join-stepstone-de",
    name: "JOIN.com & Arbeitnow (Allemagne)",
    category: "countries",
    region: "Allemagne (Berlin, Munich, Hambourg)",
    priority: "p1",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "JOIN héberge des milliers de PME/startups allemandes (DACH) qui ne paient pas LinkedIn. Arbeitnow filtre uniquement les postes anglophones.",
    tip: "En Allemagne, cherche 'Internship', 'Praktikum' (en anglais) et 'Master Thesis' (souvent 6 mois payés ~1200-1800€/mois).",
    primaryUrl: "https://join.com/jobs?query=AI+Software+Intern&country=DE",
    primaryLabel: "JOIN.com Allemagne",
    secondaryUrl: "https://www.arbeitnow.com/english-speaking-jobs?search=intern",
    secondaryLabel: "Arbeitnow (English DE)",
    tags: ["germany", "allemagne", "berlin", "munich", "dach", "english", "thesis"],
  },
  {
    id: "landingjobs-es-pt",
    name: "Landing.jobs (Portugal / Espagne / EU)",
    category: "countries",
    region: "Lisbonne, Porto, Barcelone, Madrid, Remote",
    priority: "p2",
    recommendedCv: "Software / Full-Stack EN",
    whyItWorks:
      "Plateforme tech très active en péninsule ibérique et hubs internationaux (Barcelone & Lisbonne ont beaucoup de hubs R&D anglophones).",
    tip: "Filtre sur English-speaking & Junior/Intern. Bons hubs tech à Barcelone et Lisbonne.",
    primaryUrl: "https://landing.jobs/jobs?q=intern&match_all=false",
    primaryLabel: "Ouvrir Landing.jobs",
    tags: ["spain", "portugal", "barcelona", "lisbon", "tech"],
  },

  // =========================================================================
  // 4. TECH & IA EUROPE (PLATEFORMES SPÉCIALISÉES)
  // =========================================================================
  {
    id: "wttj-otta",
    name: "Welcome to the Jungle (ex-Otta) — EU/UK",
    category: "tech_eu",
    region: "Europe & UK",
    priority: "p1",
    recommendedCv: "Software / Full-Stack EN",
    whyItWorks:
      "Offres tech qualitatives et bien filtrées (taille d'équipe, financement, stack). Version internationale distincte de la version FR.",
    tip: "Sur WTTJ, filtre impérativement Pays != France (Belgique, Luxembourg, Suisse, Allemagne, Pays-Bas, Espagne, UK) + Contrat: Stage/Internship.",
    primaryUrl:
      "https://www.welcometothejungle.com/en/jobs?query=AI%20OR%20Software%20engineer&refinementList%5Bcontract_type%5D%5B%5D=internship&refinementList%5Boffices.country_code%5D%5B%5D=BE&refinementList%5Boffices.country_code%5D%5B%5D=LU&refinementList%5Boffices.country_code%5D%5B%5D=CH&refinementList%5Boffices.country_code%5D%5B%5D=DE&refinementList%5Boffices.country_code%5D%5B%5D=NL&refinementList%5Boffices.country_code%5D%5B%5D=ES",
    primaryLabel: "WTTJ Europe (Hors FR)",
    secondaryUrl: "https://app.otta.com/",
    secondaryLabel: "Otta Matching",
    tags: ["wttj", "otta", "europe", "tech", "startups", "internship"],
  },
  {
    id: "github-internships-eu",
    name: "GitHub — Lists Tech Internships Europe",
    category: "tech_eu",
    region: "Europe (Big Tech & Quant/AI)",
    priority: "p2",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "Listes communautaires mises à jour quotidiennement avec les liens directs d'application des Big Tech, banques et licornes en Europe.",
    tip: "Idéal pour ne rater aucune ouverture de vagues Off-Cycle / Spring 2027 (Databricks, Palantir, Jane Street, Spotify, Booking, Adyen, etc.).",
    primaryUrl: "https://github.com/SimplifyJobs/Summer2026-Internships",
    primaryLabel: "SimplifyJobs GitHub",
    secondaryUrl:
      "https://github.com/search?q=europe+tech+internships+2027+OR+2026&type=repositories&s=updated",
    secondaryLabel: "Repos EU 2026/2027",
    tags: ["github", "bigtech", "list", "europe", "direct"],
  },
  {
    id: "aijobs-net",
    name: "AI-Jobs.net (Spécialisé IA / ML / Data)",
    category: "tech_eu",
    region: "Europe & Remote",
    priority: "p2",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "100 % dédié aux métiers AI, Machine Learning, MLOps et Data Science, avec filtre explicite 'Internship' et 'Entry-level'.",
    tip: "Vérifie chaque semaine les offres marquées Europe / Remote EU / Germany / Netherlands / Switzerland.",
    primaryUrl: "https://ai-jobs.net/?exp=EN&q=intern",
    primaryLabel: "AI-Jobs Internships",
    tags: ["ai", "ml", "mlops", "data", "europe"],
  },
  {
    id: "glassdoor-indeed-eu",
    name: "Glassdoor & Indeed (Pays Cibles)",
    category: "tech_eu",
    region: "BE / LU / NL / DE / CH",
    priority: "p2",
    recommendedCv: "Data / MLOps EN",
    whyItWorks:
      "Beaucoup d'entreprises industrielles, labos privés et ESN locales publient sur Indeed national sans jamais poster sur LinkedIn.",
    tip: "Utilise les domaines locaux : be.indeed.com, nl.indeed.com, ch.indeed.com, de.indeed.com — filtre 'Derniers 3 jours'.",
    primaryUrl: "https://nl.indeed.com/jobs?q=AI+OR+Software+internship&fromage=7",
    primaryLabel: "Indeed Pays-Bas (7j)",
    secondaryUrl: "https://ch.indeed.com/jobs?q=Machine+Learning+OR+Software+internship&fromage=7",
    secondaryLabel: "Indeed Suisse (7j)",
    tags: ["indeed", "glassdoor", "local", "nl", "ch", "be", "de"],
  },

  // =========================================================================
  // 5. RECHERCHE, LABS IA & INSTITUTIONS EUROPÉENNES (PAYÉS & PRESTIGIEUX)
  // =========================================================================
  {
    id: "cern-tech-student",
    name: "CERN — Technical Student Programme",
    category: "research",
    region: "Genève, Suisse (4 à 12 mois)",
    priority: "p1",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "Stage ingénieur informatique / IA de 4 à 12 mois rémunéré (~3 400 CHF/mois net), ouvert aux étudiants de pays membres UE (France). Enorme boost CV.",
    tip: "Surveille la fenêtre de sélection (comités 2 fois par an) et prépare 1 lettre de recommandation prof + relevé de notes.",
    primaryUrl: "https://careers.cern/students",
    primaryLabel: "CERN Students",
    tags: ["cern", "switzerland", "research", "paid", "prestige", "ai"],
  },
  {
    id: "esa-internships",
    name: "ESA — European Space Agency",
    category: "research",
    region: "Pays-Bas (ESTEC), Allemagne (ESOC), Italie",
    priority: "p2",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "Stages de 3 à 6 mois (Computer Vision, IA satellitaire, software engineering) rémunérés dans les centres européens de l'ESA.",
    tip: "Les campagnes ouvrent souvent en novembre/février pour les départs du semestre suivant — mets une alerte.",
    primaryUrl: "https://www.esa.int/About_Us/Careers_at_ESA/Student_Internships2",
    primaryLabel: "ESA Internships",
    tags: ["esa", "space", "research", "computer-vision", "europe"],
  },
  {
    id: "fraunhofer-dfki",
    name: "Fraunhofer / DFKI / Max Planck (Labs IA DE)",
    category: "research",
    region: "Allemagne (tout le pays)",
    priority: "p1",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "Les instituts Fraunhofer et le DFKI (centre allemand de recherche en IA) recrutent toute l'année des stagiaires PFE / Master Thesis en IA, Deep Learning et CV, en anglais et rémunérés.",
    tip: "Cherche 'Master Thesis' ou 'Internship' + 'Deep Learning' / 'Computer Vision' / 'LLM'. Très ouverts aux écoles d'ingénieurs françaises.",
    primaryUrl: "https://jobs.fraunhofer.de/?locale=en_US&q=AI+OR+%22Machine+Learning%22+internship",
    primaryLabel: "Fraunhofer Jobs (EN)",
    secondaryUrl: "https://www.dfki.de/en/web/career/job-offers",
    secondaryLabel: "DFKI AI Lab",
    tags: ["research", "fraunhofer", "dfki", "germany", "thesis", "deep-learning", "paid"],
  },
  {
    id: "euraxess-ellis",
    name: "EURAXESS & Labs Universitaires (EPFL / ETH / ELLIS)",
    category: "research",
    region: "Toute l'Europe",
    priority: "p2",
    recommendedCv: "AI / ML / MLOps EN",
    whyItWorks:
      "EURAXESS centralise les postes et stages de recherche financés en Europe. En parallèle, écrire directement aux doctorants/postdocs de labs ELLIS (EPFL, ETH, TU Munich, KU Leuven) débloque des stages hors annonces.",
    tip: "En labo de recherche public (hors Suisse/Allemagne), vérifie toujours la rémunération avant d'accepter (bourse Erasmus+ cumulable).",
    primaryUrl: "https://euraxess.ec.europa.eu/jobs/search?keywords=artificial+intelligence+internship",
    primaryLabel: "EURAXESS Europe",
    secondaryUrl: "https://ellis.eu/jobs",
    secondaryLabel: "ELLIS AI Jobs",
    tags: ["euraxess", "ellis", "research", "epfl", "eth", "labs"],
  },
];

const CATEGORY_META: { id: BoardCategory; label: string; icon: string }[] = [
  { id: "all", label: "Tous les portails", icon: "🌍" },
  { id: "startups", label: "Startups & Fondateurs", icon: "🚀" },
  { id: "ats_xray", label: "X-Ray ATS Direct", icon: "🎯" },
  { id: "countries", label: "Portails par Pays (DE/CH/LU/NL/BE)", icon: "🗺️" },
  { id: "tech_eu", label: "Tech & IA Europe", icon: "💻" },
  { id: "research", label: "Labs IA & Institutions", icon: "🔬" },
];

interface AbroadJobBoardsViewProps {
  onOpenGenerator: () => void;
}

export default function AbroadJobBoardsView({ onOpenGenerator }: AbroadJobBoardsViewProps) {
  const [selectedCategory, setSelectedCategory] = useState<BoardCategory>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [onlyPriorityOne, setOnlyPriorityOne] = useState(false);
  const [visitedToday, setVisitedToday] = useState<Record<string, boolean>>({});

  const todayKey = useMemo(() => {
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, "0");
    const d = String(now.getDate()).padStart(2, "0");
    return `resumesquad_abroad_visited_${y}-${m}-${d}`;
  }, []);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(todayKey);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (parsed && typeof parsed === "object") {
          setVisitedToday(parsed);
        }
      }
    } catch {
      // ignore storage errors
    }
  }, [todayKey]);

  const persistVisited = (next: Record<string, boolean>) => {
    setVisitedToday(next);
    try {
      localStorage.setItem(todayKey, JSON.stringify(next));
    } catch {
      // ignore storage errors
    }
  };

  const markVisited = (id: string) => {
    if (!visitedToday[id]) {
      persistVisited({ ...visitedToday, [id]: true });
    }
  };

  const toggleVisited = (id: string) => {
    persistVisited({ ...visitedToday, [id]: !visitedToday[id] });
  };

  const resetVisitedToday = () => {
    persistVisited({});
  };

  const filteredBoards = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return ABROAD_JOB_BOARDS.filter((board) => {
      if (selectedCategory !== "all" && board.category !== selectedCategory) return false;
      if (onlyPriorityOne && board.priority !== "p1") return false;
      if (!q) return true;
      const haystack = [
        board.name,
        board.region,
        board.whyItWorks,
        board.tip,
        board.recommendedCv,
        ...board.tags,
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [selectedCategory, searchQuery, onlyPriorityOne]);

  const p1Boards = ABROAD_JOB_BOARDS.filter((b) => b.priority === "p1");
  const visitedCount = ABROAD_JOB_BOARDS.filter((b) => visitedToday[b.id]).length;
  const visitedP1Count = p1Boards.filter((b) => visitedToday[b.id]).length;

  const getPriorityBadge = (priority: PriorityLevel) => {
    if (priority === "p1") {
      return (
        <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 text-[10px] font-bold">
          🔥 Priorité 1
        </span>
      );
    }
    if (priority === "p2") {
      return (
        <span className="px-2 py-0.5 rounded-full bg-blue-500/15 text-blue-300 border border-blue-500/30 text-[10px] font-semibold">
          ⭐ Fort potentiel
        </span>
      );
    }
    return (
      <span className="px-2 py-0.5 rounded-full bg-zinc-500/15 text-zinc-300 border border-zinc-500/30 text-[10px] font-medium">
        Complément
      </span>
    );
  };

  return (
    <div className="space-y-6">
      {/* Bandeau d'en-tête + Routine quotidienne */}
      <div className="bg-[#18181b] border border-[#27272a] rounded-2xl p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base md:text-lg font-bold text-white flex items-center gap-2">
              <span>🌍</span> Portails pour Postuler à l&apos;Étranger (Hors France)
            </h2>
            <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 text-[11px] font-semibold">
              {ABROAD_JOB_BOARDS.length} plateformes pré-filtrées
            </span>
          </div>
          <p className="text-xs text-[#a1a1aa] max-w-3xl">
            Liens directs déjà filtrés sur les stages PFE / Internships Tech, IA &amp; Full-Stack en Europe (hors LinkedIn).
            Clique sur un portail pour le marquer automatiquement comme vérifié aujourd&apos;hui, puis colle toute offre intéressante dans le Générateur.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="px-3.5 py-2 rounded-xl bg-[#09090b] border border-[#27272a] text-xs space-y-0.5">
            <div className="text-[#a1a1aa] text-[10px] uppercase tracking-wider font-semibold">
              Tour du jour
            </div>
            <div className="text-white font-bold flex items-center gap-2">
              <span className="text-emerald-400">
                {visitedCount}/{ABROAD_JOB_BOARDS.length}
              </span>
              <span className="text-[#71717a] font-normal">
                (P1 : {visitedP1Count}/{p1Boards.length})
              </span>
            </div>
          </div>

          {visitedCount > 0 && (
            <button
              onClick={resetVisitedToday}
              className="px-3 py-2 rounded-xl bg-[#27272a] hover:bg-[#3f3f46] text-xs text-[#a1a1aa] hover:text-white transition"
              title="Réinitialiser les coches du jour"
            >
              ↺ Reset
            </button>
          )}

          <button
            onClick={onOpenGenerator}
            className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white transition flex items-center gap-1.5"
          >
            <span>⚡</span>
            <span>Coller une offre dans le Générateur</span>
          </button>
        </div>
      </div>

      {/* Routine recommandée (15 min / jour) */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <div className="bg-[#18181b] border border-emerald-500/20 rounded-xl p-3.5 space-y-1">
          <div className="text-xs font-bold text-emerald-300">1. Matin — 10 min (Startups &amp; X-Ray)</div>
          <p className="text-[11px] text-[#a1a1aa]">
            Check <strong className="text-white">Wellfound</strong>, <strong className="text-white">X-Ray Ashby</strong> et{" "}
            <strong className="text-white">X-Ray Greenhouse (7j)</strong>. Envoie 2 à 3 candidatures courtes directes.
          </p>
        </div>
        <div className="bg-[#18181b] border border-blue-500/20 rounded-xl p-3.5 space-y-1">
          <div className="text-xs font-bold text-blue-300">2. Midi — 10 min (Portails Locaux)</div>
          <p className="text-[11px] text-[#a1a1aa]">
            Alterne <strong className="text-white">Moovijob (Lux)</strong>, <strong className="text-white">Magnet.me (NL)</strong>,{" "}
            <strong className="text-white">ICTJob (BE)</strong>, <strong className="text-white">JOIN (DE)</strong> et{" "}
            <strong className="text-white">SwissDevJobs (CH)</strong>.
          </p>
        </div>
        <div className="bg-[#18181b] border border-purple-500/20 rounded-xl p-3.5 space-y-1">
          <div className="text-xs font-bold text-purple-300">3. Hebdo — Labs &amp; Institutions</div>
          <p className="text-[11px] text-[#a1a1aa]">
            1 fois par semaine : vérifie <strong className="text-white">Fraunhofer / DFKI</strong>,{" "}
            <strong className="text-white">CERN</strong>, <strong className="text-white">ESA</strong> et{" "}
            <strong className="text-white">The Hub (Nordics)</strong>.
          </p>
        </div>
      </div>

      {/* Barre de filtres + Recherche */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 bg-[#18181b] border border-[#27272a] p-3.5 rounded-2xl">
        <div className="flex flex-wrap items-center gap-1.5">
          {CATEGORY_META.map((cat) => {
            const count =
              cat.id === "all"
                ? ABROAD_JOB_BOARDS.length
                : ABROAD_JOB_BOARDS.filter((b) => b.category === cat.id).length;
            const active = selectedCategory === cat.id;
            return (
              <button
                key={cat.id}
                onClick={() => setSelectedCategory(cat.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-medium transition flex items-center gap-1.5 ${
                  active
                    ? "bg-blue-600 text-white shadow-sm"
                    : "bg-[#09090b] text-[#a1a1aa] hover:text-white border border-[#27272a]"
                }`}
              >
                <span>{cat.icon}</span>
                <span>{cat.label}</span>
                <span className={`text-[10px] px-1.5 rounded-full ${active ? "bg-white/20" : "bg-[#27272a]"}`}>
                  {count}
                </span>
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setOnlyPriorityOne((v) => !v)}
            className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition whitespace-nowrap ${
              onlyPriorityOne
                ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40"
                : "bg-[#09090b] text-[#a1a1aa] border-[#27272a] hover:text-white"
            }`}
          >
            🔥 P1 uniquement
          </button>
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Filtrer (Suisse, Ashby, CERN...)"
            className="w-full md:w-56 px-3 py-1.5 rounded-xl bg-[#09090b] border border-[#27272a] text-xs text-white placeholder-[#71717a] focus:outline-none focus:border-blue-500"
          />
        </div>
      </div>

      {/* Grille des plateformes */}
      {filteredBoards.length === 0 ? (
        <div className="bg-[#18181b] border border-[#27272a] rounded-2xl p-8 text-center text-sm text-[#a1a1aa]">
          Aucun portail ne correspond à ce filtre.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {filteredBoards.map((board) => {
            const isDone = Boolean(visitedToday[board.id]);
            return (
              <div
                key={board.id}
                className={`rounded-2xl p-4 border transition flex flex-col justify-between gap-3 ${
                  isDone
                    ? "bg-[#121614] border-emerald-500/35"
                    : "bg-[#18181b] border-[#27272a] hover:border-[#3f3f46]"
                }`}
              >
                <div className="space-y-2.5">
                  {/* En-tête carte */}
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-1">
                      <h3 className="text-sm font-bold text-white leading-tight">{board.name}</h3>
                      <div className="text-[11px] text-[#a1a1aa] flex items-center gap-1.5">
                        <span>📍</span>
                        <span>{board.region}</span>
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0">
                      {getPriorityBadge(board.priority)}
                      <button
                        onClick={() => toggleVisited(board.id)}
                        title={isDone ? "Marquer comme non vérifié" : "Marquer comme vérifié aujourd'hui"}
                        className={`w-6 h-6 rounded-lg border text-xs flex items-center justify-center transition ${
                          isDone
                            ? "bg-emerald-500/20 border-emerald-500/50 text-emerald-300"
                            : "bg-[#09090b] border-[#27272a] text-[#71717a] hover:text-white"
                        }`}
                      >
                        {isDone ? "✓" : ""}
                      </button>
                    </div>
                  </div>

                  {/* Pourquoi ça convertit */}
                  <p className="text-xs text-[#d4d4d8] leading-relaxed">{board.whyItWorks}</p>

                  {/* Astuce + CV recommandé */}
                  <div className="space-y-1.5 pt-1">
                    <div className="text-[11px] px-2.5 py-1.5 rounded-lg bg-[#09090b] border border-[#27272a] text-[#a1a1aa]">
                      <span className="text-amber-300 font-semibold">Astuce : </span>
                      {board.tip}
                    </div>
                    <div className="text-[11px] text-blue-300 flex items-center gap-1.5">
                      <span>📄</span>
                      <span className="text-[#71717a]">CV conseillé :</span>
                      <span className="font-medium text-blue-300">{board.recommendedCv}</span>
                    </div>
                  </div>
                </div>

                {/* Boutons d'action */}
                <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-[#27272a]/80">
                  <a
                    href={board.primaryUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    onClick={() => markVisited(board.id)}
                    className="flex-1 text-center px-3 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold transition inline-flex items-center justify-center gap-1.5"
                  >
                    <span>{board.primaryLabel}</span>
                    <span className="text-[10px]">↗</span>
                  </a>
                  {board.secondaryUrl && board.secondaryLabel && (
                    <a
                      href={board.secondaryUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      onClick={() => markVisited(board.id)}
                      className="px-3 py-2 rounded-xl bg-[#27272a] hover:bg-[#3f3f46] text-[#e4e4e7] text-xs font-medium transition inline-flex items-center gap-1"
                    >
                      <span>{board.secondaryLabel}</span>
                      <span className="text-[10px]">↗</span>
                    </a>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
