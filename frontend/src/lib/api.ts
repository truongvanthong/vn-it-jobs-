import type {
  HealthResponse,
  LocationsStatsResponse,
  MarketFilters,
  PaginatedJobsResponse,
  ParsedCVResponse,
  RagStatusResponse,
  SalaryStatsResponse,
  SkillGapResponse,
  SkillsStatsResponse,
} from "../types/api";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "https://vn-it-jobs-api.onrender.com"
).replace(/\/$/, "");

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  });
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE_URL}${path}`, init);
  if (!resp.ok) {
    let detail = `${resp.status} ${resp.statusText}`;
    try {
      const errBody = (await resp.json()) as { detail?: string };
      if (errBody.detail) detail = errBody.detail;
    } catch {
      // keep default status text
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export function remoteModeToBool(mode: MarketFilters["remoteMode"]): boolean | undefined {
  if (mode === "remote") return true;
  if (mode === "onsite") return false;
  return undefined;
}

export const api = {
  getHealth: () => fetchJson<HealthResponse>("/health"),

  getSkillsStats: (filters: MarketFilters, limit = 15) =>
    fetchJson<SkillsStatsResponse>(
      `/stats/skills${buildQuery({
        limit,
        country: filters.country || undefined,
        is_remote: remoteModeToBool(filters.remoteMode),
        role_category: filters.roleCategory || undefined,
      })}`
    ),

  getSalaryStats: (filters: MarketFilters) =>
    fetchJson<SalaryStatsResponse>(
      `/stats/salary${buildQuery({
        country: filters.country || undefined,
        is_remote: remoteModeToBool(filters.remoteMode),
        role_category: filters.roleCategory || undefined,
      })}`
    ),

  getLocationsStats: (filters: MarketFilters) =>
    fetchJson<LocationsStatsResponse>(
      `/stats/locations${buildQuery({
        country: filters.country || undefined,
        is_remote: remoteModeToBool(filters.remoteMode),
      })}`
    ),

  getJobs: (params: {
    filters: MarketFilters;
    skill?: string;
    seniority?: string;
    salaryDisclosed?: boolean;
    q?: string;
    page?: number;
    pageSize?: number;
  }) =>
    fetchJson<PaginatedJobsResponse>(
      `/jobs${buildQuery({
        country: params.filters.country || undefined,
        is_remote: remoteModeToBool(params.filters.remoteMode),
        role_category: params.filters.roleCategory || undefined,
        skill: params.skill || undefined,
        seniority_level: params.seniority || undefined,
        salary_disclosed: params.salaryDisclosed,
        q: params.q || undefined,
        page: params.page ?? 1,
        page_size: params.pageSize ?? 15,
      })}`
    ),

  getRagStatus: () => fetchJson<RagStatusResponse>("/rag/status"),

  parseCvFile: async (file: File): Promise<ParsedCVResponse> => {
    const form = new FormData();
    form.append("file", file);
    return fetchJson<ParsedCVResponse>("/rag/parse-cv", {
      method: "POST",
      body: form,
    });
  },

  analyzeSkillGap: (payload: {
    cv_text: string;
    target_role?: string | null;
    is_remote?: boolean | null;
    top_k: number;
  }) =>
    fetchJson<SkillGapResponse>("/rag/skill-gap", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};
