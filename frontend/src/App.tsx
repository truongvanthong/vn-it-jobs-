import { useEffect, useState } from "react";
import { AlertCircle, Loader2, RefreshCw } from "lucide-react";

import { CvAdvisor } from "./components/CvAdvisor";
import { JobExplorer } from "./components/JobExplorer";
import { MarketOverview } from "./components/MarketOverview";
import { ActiveTab, Navbar } from "./components/Navbar";
import { useTheme } from "./hooks/useTheme";
import { api } from "./lib/api";
import type {
  HealthResponse,
  LocationsStatsResponse,
  MarketFilters,
  SalaryStatsResponse,
  SkillsStatsResponse,
} from "./types/api";

export default function App() {
  const { isDark, toggleTheme } = useTheme();
  const [activeTab, setActiveTab] = useState<ActiveTab>("overview");
  const [filters, setFilters] = useState<MarketFilters>({
    country: "",
    remoteMode: "all",
    roleCategory: "",
  });

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [skillsData, setSkillsData] = useState<SkillsStatsResponse | null>(null);
  const [salaryData, setSalaryData] = useState<SalaryStatsResponse | null>(null);
  const [locationsData, setLocationsData] = useState<LocationsStatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [slowStart, setSlowStart] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  useEffect(() => {
    api
      .getHealth()
      .then(setHealth)
      .catch(() => {
        // Handled by main stats loader below
      });
  }, [reloadTick]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    const slowTimer = window.setTimeout(() => {
      if (active) setSlowStart(true);
    }, 3000);

    Promise.all([
      api.getSkillsStats(filters, 15),
      api.getSalaryStats(filters),
      api.getLocationsStats(filters),
    ])
      .then(([skills, salary, locations]) => {
        if (!active) return;
        setSkillsData(skills);
        setSalaryData(salary);
        setLocationsData(locations);
      })
      .catch((err: Error) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        window.clearTimeout(slowTimer);
        if (active) {
          setLoading(false);
          setSlowStart(false);
        }
      });

    return () => {
      active = false;
      window.clearTimeout(slowTimer);
    };
  }, [filters, reloadTick]);

  return (
    <div className="min-h-screen bg-[#FAFAFB] bg-analytics-grid transition-colors duration-200 dark:bg-[#09090B]">
      <Navbar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        health={health}
        isDark={isDark}
        onToggleTheme={toggleTheme}
      />

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {slowStart && loading && (
          <div className="mb-5 flex items-center gap-3 rounded-2xl border border-indigo-200 bg-indigo-50/80 px-4 py-3 text-xs text-indigo-800 dark:border-indigo-500/30 dark:bg-indigo-500/10 dark:text-indigo-200">
            <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
            <span>
              Đang đánh thức FastAPI trên Render Free (có thể mất ~20–40 giây ở lần truy cập đầu
              sau 15 phút ngủ đông)...
            </span>
          </div>
        )}

        {error && (
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300">
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>Không thể tải dữ liệu từ FastAPI: {error}</span>
            </div>
            <button
              type="button"
              onClick={() => setReloadTick((t) => t + 1)}
              className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1 font-medium text-white hover:bg-rose-500"
            >
              <RefreshCw className="h-3 w-3" />
              Thử lại
            </button>
          </div>
        )}

        {activeTab === "overview" && (
          <MarketOverview
            filters={filters}
            onFiltersChange={setFilters}
            skillsData={skillsData}
            salaryData={salaryData}
            locationsData={locationsData}
            loading={loading}
            isDark={isDark}
          />
        )}

        {activeTab === "jobs" && (
          <JobExplorer
            filters={filters}
            onFiltersChange={setFilters}
            availableSkills={skillsData?.top_skills ?? []}
          />
        )}

        {activeTab === "advisor" && <CvAdvisor isDark={isDark} />}
      </main>

      <footer className="mt-10 border-t border-slate-200/80 py-6 text-center text-xs text-slate-500 dark:border-white/[0.06] dark:text-zinc-500">
        VN IT Job Market Data Platform · Official Public APIs (SmartRecruiters, Jobicy, Greenhouse) · dbt Star
        Schema · Qdrant + Gemini RAG
      </footer>
    </div>
  );
}
