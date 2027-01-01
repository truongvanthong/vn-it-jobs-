export interface HealthResponse {
  status: string;
  database_ok: boolean;
  warehouse_ready: boolean;
  total_jobs: number;
  last_updated_at: string | null;
}

export interface JobItem {
  job_key: string;
  source: string;
  source_job_id: string;
  title: string;
  company: string;
  city: string;
  region: string;
  country: string;
  is_remote: boolean;
  role_category: string;
  seniority_level: string;
  employment_type: string | null;
  salary_raw: string | null;
  salary_min_vnd_monthly: number | null;
  salary_max_vnd_monthly: number | null;
  salary_is_disclosed: boolean;
  is_cross_source_duplicate: boolean;
  is_active: boolean;
  first_seen_date: string;
  last_seen_date: string;
  skills: string[];
  url: string;
}

export interface PaginatedJobsResponse {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: JobItem[];
}

export interface SkillStatItem {
  skill_name: string;
  skill_category: string;
  job_count: number;
  share_pct: number;
}

export interface WeeklySkillTrendItem {
  week_start_date: string;
  skill_name: string;
  job_count: number;
}

export interface SkillsStatsResponse {
  total_jobs: number;
  last_updated_at: string | null;
  top_skills: SkillStatItem[];
  weekly_trends: WeeklySkillTrendItem[];
}

export interface SalarySummary {
  min_vnd_monthly: number | null;
  p25_vnd_monthly: number | null;
  median_vnd_monthly: number | null;
  p75_vnd_monthly: number | null;
  max_vnd_monthly: number | null;
}

export interface DisclosedJobSalary {
  job_key: string;
  source: string;
  title: string;
  company: string;
  city: string;
  is_remote: boolean;
  role_category: string;
  seniority_level: string;
  salary_raw: string | null;
  salary_min_vnd_monthly: number | null;
  salary_max_vnd_monthly: number | null;
  salary_mid_vnd_monthly: number | null;
}

export interface SalaryStatsResponse {
  total_jobs: number;
  disclosed_count: number;
  disclosed_pct: number;
  fx_rate_date: string | null;
  last_updated_at: string | null;
  overall_summary: SalarySummary;
  disclosed_jobs: DisclosedJobSalary[];
}

export interface LocationStatItem {
  city: string;
  region: string;
  country: string;
  is_remote: boolean;
  job_count: number;
  share_pct: number;
  disclosed_salary_count: number;
}

export interface LocationsStatsResponse {
  total_jobs: number;
  last_updated_at: string | null;
  locations: LocationStatItem[];
}

export interface RagStatusResponse {
  enabled: boolean;
  gemini_configured: boolean;
  qdrant_reachable: boolean;
  collection_name: string;
  indexed_vectors: number;
  embedding_model: string;
  generation_model: string;
  detail: string | null;
}

export interface ParsedCVResponse {
  filename: string;
  file_type: string;
  page_count: number | null;
  char_count: number;
  detected_skills: string[];
  inferred_role_category: string | null;
  redacted_text: string;
}

export interface MissingSkillItem {
  skill_name: string;
  demand_count: number;
  demand_share_pct: number;
  supporting_job_indices: number[];
}

export interface JobCitation {
  index: number;
  job_key: string;
  source: string;
  title: string;
  company: string;
  city: string;
  country: string;
  is_remote: boolean;
  role_category: string;
  seniority_level: string;
  similarity_score: number;
  job_skills: string[];
  matched_skills: string[];
  missing_skills: string[];
  url: string;
}

export interface SkillGapResponse {
  cv_skills: string[];
  matched_skills: string[];
  missing_skills: MissingSkillItem[];
  retrieved_count: number;
  model_used: string;
  advice_markdown: string;
  citations: JobCitation[];
}

export interface MarketFilters {
  country: string;
  remoteMode: "all" | "onsite" | "remote";
  roleCategory: string;
}
