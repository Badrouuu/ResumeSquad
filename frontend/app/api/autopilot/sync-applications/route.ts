import { NextResponse } from "next/server";
import path from "path";
import fs from "fs";

export const dynamic = "force-dynamic";

function getSupabaseConfig() {
  const rawUrl = (process.env.SUPABASE_URL || "").trim();
  const key = (process.env.SUPABASE_SERVICE_ROLE_KEY || "").trim();
  if (!rawUrl || !key) return null;
  const cleanBase = rawUrl.replace(/\/rest\/v1\/?$/, "").replace(/\/$/, "");
  return {
    endpoint: `${cleanBase}/rest/v1/applications`,
    key,
  };
}

function supabaseHeaders(key: string, extra?: Record<string, string>): Record<string, string> {
  const headers: Record<string, string> = {
    apikey: key,
    "Content-Type": "application/json",
    Accept: "application/json",
    ...extra,
  };
  if (key.startsWith("eyJ")) {
    headers["Authorization"] = `Bearer ${key}`;
  }
  return headers;
}

function inferCountry(location: string): string {
  const loc = (location || "").toLowerCase();
  if (loc.includes("suisse") || loc.includes("switzerland") || loc.includes("zurich") || loc.includes("geneva") || loc.includes("lausanne")) {
    return "Suisse";
  }
  if (loc.includes("luxembourg")) return "Luxembourg";
  if (loc.includes("belgi") || loc.includes("brussels") || loc.includes("bruxelles")) return "Belgique";
  if (loc.includes("germany") || loc.includes("allemagne") || loc.includes("munich") || loc.includes("berlin")) return "Allemagne";
  return "International";
}

function toSupabaseRow(app: any) {
  const company = String(app.company || "Entreprise").trim();
  const title = String(app.title || "Stage IA").trim();
  const id = String(app.id || `app-${company}-${title}`.toLowerCase().replace(/[^a-z0-9-]+/g, "-").slice(0, 64));
  const rawDate = String(app.date || app.appliedDate || "").trim();
  const isoDate = /^\d{4}-\d{2}-\d{2}$/.test(rawDate)
    ? `${rawDate}T12:00:00Z`
    : rawDate.includes("T")
    ? rawDate
    : new Date().toISOString();

  const status = String(app.status || "en_attente").trim();
  const url = String(app.url || app.jobUrl || "").trim();
  const portalUrl = String(app.portal_url || app.jobUrl || url).trim();

  return {
    id,
    company,
    title,
    location: String(app.location || app.country || "").trim(),
    url,
    portal_url: portalUrl,
    status,
    mode: String(app.mode || (status === "a_finaliser_manuellement" ? "manual" : "easy_apply")),
    cv_name: String(app.cv_name || "").trim(),
    priority_score: Number.isFinite(Number(app.priority_score)) ? Math.max(1, Math.min(10, Number(app.priority_score))) : 7,
    reason: String(app.reason || app.notes || "").trim().slice(0, 1000),
    screenshot: String(app.screenshot || "").trim(),
    date: isoDate,
    updated_at: new Date().toISOString(),
  };
}

function fromSupabaseRow(row: any) {
  const location = row.location || "International";
  const appliedDate = typeof row.date === "string" && row.date.length >= 10 ? row.date.slice(0, 10) : new Date().toISOString().slice(0, 10);
  const prio = Number(row.priority_score || 7);
  return {
    id: row.id,
    company: row.company,
    title: row.title,
    location,
    country: inferCountry(location),
    appliedDate,
    date: row.date,
    atsScore: Math.min(99, 75 + prio * 2),
    priority_score: prio,
    status: row.status || "en_attente",
    mode: row.mode || "easy_apply",
    cv_name: row.cv_name || "",
    notes: row.reason || "",
    reason: row.reason || "",
    jobUrl: row.portal_url || row.url || "",
    url: row.url || "",
    portal_url: row.portal_url || "",
    screenshot: row.screenshot || "",
    source: "Supabase Cloud Sync",
  };
}

function getApplicationsFiles() {
  const cwd = process.cwd();
  const isServerless = process.env.VERCEL === "1" || Boolean(process.env.AWS_LAMBDA_FUNCTION_NAME);

  const rootDir = fs.existsSync(path.resolve(cwd, "backend"))
    ? cwd
    : path.resolve(cwd, "..");

  const serverlessFile = path.resolve("/tmp", "backend_data", "applications_history.json");
  const publicFile = path.resolve(cwd, "public", "data", "applications_history.json");
  const publicAltFile = path.resolve(rootDir, "frontend", "public", "data", "applications_history.json");
  const backendFile = path.resolve(rootDir, "backend", "data", "applications_history.json");

  return { serverlessFile, publicFile, publicAltFile, backendFile, isServerless };
}

function loadLocalApplicationsList(): any[] {
  const { serverlessFile, publicFile, publicAltFile, backendFile } = getApplicationsFiles();
  const candidates = [serverlessFile, publicFile, publicAltFile, backendFile];
  for (const filePath of candidates) {
    if (fs.existsSync(filePath)) {
      try {
        const raw = fs.readFileSync(filePath, "utf-8").trim();
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed) && parsed.length > 0) {
            return parsed;
          }
        }
      } catch {}
    }
  }
  return [];
}

async function fetchFromSupabase(): Promise<any[] | null> {
  const sb = getSupabaseConfig();
  if (!sb) return null;
  try {
    const res = await fetch(`${sb.endpoint}?select=*&order=date.desc&limit=500`, {
      method: "GET",
      headers: supabaseHeaders(sb.key),
      cache: "no-store",
    });
    if (!res.ok) return null;
    const rows = await res.json();
    if (!Array.isArray(rows)) return null;
    return rows.map(fromSupabaseRow);
  } catch {
    return null;
  }
}

export async function GET() {
  try {
    const sbApps = await fetchFromSupabase();
    if (sbApps && sbApps.length > 0) {
      return NextResponse.json({
        success: true,
        source: "supabase",
        count: sbApps.length,
        applications: sbApps,
      });
    }

    const applications = loadLocalApplicationsList();
    return NextResponse.json({
      success: true,
      source: "local_json",
      count: applications.length,
      applications,
    });
  } catch (err: any) {
    return NextResponse.json({ success: false, error: err.message }, { status: 500 });
  }
}

export async function POST(request: Request) {
  try {
    const body = await request.json().catch(() => ({}));
    const incoming: any[] = [];

    if (body.application && typeof body.application === "object") {
      incoming.push(body.application);
    }
    if (Array.isArray(body.applications)) {
      incoming.push(...body.applications);
    }

    if (incoming.length === 0) {
      return NextResponse.json(
        { success: false, error: "Aucune candidature fournie dans le payload (clé 'application' ou 'applications')." },
        { status: 400 }
      );
    }

    // 1. Persistance Cloud temps réel dans Supabase si configuré
    const sb = getSupabaseConfig();
    let supabaseSynced = false;
    if (sb) {
      try {
        const dedupMap = new Map<string, any>();
        for (const app of incoming) {
          const row = toSupabaseRow(app);
          dedupMap.set(row.id, row);
        }
        const res = await fetch(`${sb.endpoint}?on_conflict=id`, {
          method: "POST",
          headers: supabaseHeaders(sb.key, { Prefer: "resolution=merge-duplicates,return=minimal" }),
          body: JSON.stringify(Array.from(dedupMap.values())),
        });
        supabaseSynced = res.ok;
      } catch {}
    }

    // 2. Miroir JSON local (utile en développement local)
    const currentApps = loadLocalApplicationsList();
    const existingIds = new Set(currentApps.map((a: any) => a.id));
    const existingKeys = new Set(
      currentApps.map((a: any) => `${(a.company || "").toLowerCase().trim()}::${(a.title || "").toLowerCase().trim()}`)
    );

    const toPrepend: any[] = [];
    for (const app of incoming) {
      const key = `${(app.company || "").toLowerCase().trim()}::${(app.title || "").toLowerCase().trim()}`;
      if (app.id && existingIds.has(app.id)) {
        const idx = currentApps.findIndex((a: any) => a.id === app.id);
        if (idx !== -1) {
          currentApps[idx] = { ...currentApps[idx], ...app };
        }
      } else if (!existingKeys.has(key)) {
        existingIds.add(app.id);
        existingKeys.add(key);
        toPrepend.push(app);
      }
    }

    const merged = [...toPrepend, ...currentApps];
    const { serverlessFile, publicFile, publicAltFile, backendFile } = getApplicationsFiles();
    const targetFiles = [serverlessFile, publicFile, publicAltFile, backendFile];
    for (const target of targetFiles) {
      try {
        const dir = path.dirname(target);
        if (!fs.existsSync(dir)) {
          fs.mkdirSync(dir, { recursive: true });
        }
        fs.writeFileSync(target, JSON.stringify(merged, null, 2), "utf-8");
      } catch {}
    }

    const latestApps = (supabaseSynced ? await fetchFromSupabase() : null) || merged;

    return NextResponse.json({
      success: true,
      supabaseSynced,
      message: `${incoming.length} candidature(s) synchronisée(s) avec succès !`,
      count: latestApps.length,
      applications: latestApps,
    });
  } catch (err: any) {
    return NextResponse.json({ success: false, error: err.message }, { status: 500 });
  }
}
