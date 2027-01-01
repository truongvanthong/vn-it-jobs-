import { BarChart3, Briefcase, ExternalLink, Moon, Sparkles, Sun } from "lucide-react";

import { API_BASE_URL } from "../lib/api";
import { formatVnTimestamp } from "../lib/format";
import type { HealthResponse } from "../types/api";

export type ActiveTab = "overview" | "jobs" | "advisor";

interface NavbarProps {
  activeTab: ActiveTab;
  onTabChange: (tab: ActiveTab) => void;
  health: HealthResponse | null;
  isDark: boolean;
  onToggleTheme: () => void;
}

const NAV_ITEMS: { id: ActiveTab; label: string; icon: typeof BarChart3 }[] = [
  { id: "overview", label: "Thị trường", icon: BarChart3 },
  { id: "jobs", label: "Tra cứu tin", icon: Briefcase },
  { id: "advisor", label: "Phân tích CV (RAG)", icon: Sparkles },
];

export function Navbar({
  activeTab,
  onTabChange,
  health,
  isDark,
  onToggleTheme,
}: NavbarProps) {
  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/80 backdrop-blur-md dark:border-white/[0.08] dark:bg-[#09090B]/80">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        {/* Brand */}
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 text-white shadow-sm">
            <BarChart3 className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-display text-base font-bold tracking-tight text-slate-900 dark:text-zinc-50">
                VN IT Jobs
              </span>
              <span className="hidden rounded-full border border-indigo-200 bg-indigo-50 px-2 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider text-indigo-700 sm:inline-block dark:border-indigo-500/30 dark:bg-indigo-500/10 dark:text-indigo-300">
                Intelligence
              </span>
            </div>
            <p className="text-[11px] text-slate-500 dark:text-zinc-400">
              {health ? (
                <span className="inline-flex items-center gap-1.5">
                  <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-500" />
                  <span className="tabular-nums">{health.total_jobs} tin</span>
                  <span>·</span>
                  <span>Cập nhật {formatVnTimestamp(health.last_updated_at)}</span>
                </span>
              ) : (
                "Đang kết nối kho dữ liệu..."
              )}
            </p>
          </div>
        </div>

        {/* Center Segmented Nav */}
        <nav className="order-3 flex w-full items-center gap-1 rounded-xl border border-slate-200/80 bg-slate-100/80 p-1 sm:order-2 sm:w-auto dark:border-white/[0.08] dark:bg-zinc-900/90">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => onTabChange(id)}
                className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-medium transition-all sm:flex-initial sm:text-sm ${
                  active
                    ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-zinc-50"
                    : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-100"
                }`}
              >
                <Icon
                  className={`h-4 w-4 ${
                    active ? "text-indigo-600 dark:text-indigo-400" : "opacity-75"
                  }`}
                />
                <span>{label}</span>
              </button>
            );
          })}
        </nav>

        {/* Right Controls */}
        <div className="order-2 flex items-center gap-2 sm:order-3">
          <a
            href={`${API_BASE_URL}/docs`}
            target="_blank"
            rel="noreferrer"
            className="hidden items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 transition hover:border-slate-300 hover:text-slate-900 md:inline-flex dark:border-white/10 dark:text-zinc-400 dark:hover:border-white/20 dark:hover:text-zinc-100"
          >
            API Docs
            <ExternalLink className="h-3 w-3" />
          </a>

          <button
            type="button"
            onClick={onToggleTheme}
            aria-label="Chuyển giao diện Sáng / Tối"
            title={isDark ? "Chuyển sang Clean Light SaaS" : "Chuyển sang Dark Analytics"}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:border-indigo-300 hover:text-indigo-600 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-300 dark:hover:border-indigo-500/40 dark:hover:text-indigo-300"
          >
            {isDark ? <Sun className="h-3.5 w-3.5 text-amber-400" /> : <Moon className="h-3.5 w-3.5 text-indigo-600" />}
            <span className="hidden sm:inline">{isDark ? "Light" : "Dark"}</span>
          </button>
        </div>
      </div>
    </header>
  );
}
