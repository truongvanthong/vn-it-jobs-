import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, Search } from "lucide-react";

import { api } from "../lib/api";
import { ROLE_OPTIONS, roleLabel, SENIORITY_OPTIONS } from "../lib/format";
import type { MarketFilters, PaginatedJobsResponse, SkillStatItem } from "../types/api";

interface JobExplorerProps {
  filters: MarketFilters;
  onFiltersChange: (next: MarketFilters) => void;
  availableSkills: SkillStatItem[];
}

export function JobExplorer({ filters, onFiltersChange, availableSkills }: JobExplorerProps) {
  const [searchInput, setSearchInput] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [selectedSkill, setSelectedSkill] = useState("");
  const [seniority, setSeniority] = useState("");
  const [salaryOnly, setSalaryOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<PaginatedJobsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebouncedQuery(searchInput.trim());
      setPage(1);
    }, 300);
    return () => window.clearTimeout(t);
  }, [searchInput]);

  useEffect(() => {
    setPage(1);
  }, [filters, selectedSkill, seniority, salaryOnly]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    api
      .getJobs({
        filters,
        skill: selectedSkill || undefined,
        seniority: seniority || undefined,
        salaryDisclosed: salaryOnly ? true : undefined,
        q: debouncedQuery || undefined,
        page,
        pageSize: 15,
      })
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err: Error) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [filters, selectedSkill, seniority, salaryOnly, debouncedQuery, page]);

  return (
    <div className="space-y-4">
      {/* Search & Filters */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
          <div className="relative md:col-span-4">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Tìm theo chức danh hoặc công ty (VD: Python, Grab)..."
              className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 pl-9 pr-3 text-sm text-slate-900 outline-none transition focus:border-indigo-500 focus:bg-white dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-100 dark:focus:bg-zinc-900"
            />
          </div>

          <select
            value={selectedSkill}
            onChange={(e) => setSelectedSkill(e.target.value)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-800 outline-none focus:border-indigo-500 md:col-span-2 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-100"
          >
            <option value="">Tất cả kỹ năng</option>
            {availableSkills.map((s) => (
              <option key={s.skill_name} value={s.skill_name}>
                {s.skill_name} ({s.job_count})
              </option>
            ))}
          </select>

          <select
            value={filters.roleCategory}
            onChange={(e) => onFiltersChange({ ...filters, roleCategory: e.target.value })}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-800 outline-none focus:border-indigo-500 md:col-span-2 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-100"
          >
            {ROLE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <select
            value={seniority}
            onChange={(e) => setSeniority(e.target.value)}
            className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-800 outline-none focus:border-indigo-500 md:col-span-2 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-100"
          >
            {SENIORITY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 md:col-span-2 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-300">
            <input
              type="checkbox"
              checked={salaryOnly}
              onChange={(e) => setSalaryOnly(e.target.checked)}
              className="h-3.5 w-3.5 rounded accent-indigo-600"
            />
            Chỉ tin có lương
          </label>
        </div>
      </div>

      {/* Results Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-card dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
        <div className="flex items-center justify-between border-b border-slate-200/80 px-5 py-3 text-xs text-slate-500 dark:border-white/[0.08] dark:text-zinc-400">
          <span>
            Tìm thấy <strong className="font-mono text-slate-900 dark:text-zinc-100">{data?.total ?? 0}</strong> tin
            tuyển dụng phù hợp
          </span>
          {data && data.total_pages > 0 && (
            <span className="font-mono tabular-nums">
              Trang {data.page} / {data.total_pages}
            </span>
          )}
        </div>

        {error && (
          <div className="p-6 text-center text-sm text-rose-600 dark:text-rose-400">{error}</div>
        )}

        {loading ? (
          <div className="space-y-3 p-5">
            {[1, 2, 3, 4, 5].map((n) => (
              <div
                key={n}
                className="h-12 animate-pulse rounded-xl bg-slate-100 dark:bg-zinc-900"
              />
            ))}
          </div>
        ) : data?.items.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200/80 bg-slate-50/70 text-slate-500 dark:border-white/[0.08] dark:bg-zinc-900/50 dark:text-zinc-400">
                  <th className="px-5 py-3 font-medium">Chức danh & Công ty</th>
                  <th className="px-4 py-3 font-medium">Địa điểm</th>
                  <th className="px-4 py-3 font-medium">Nhóm / Cấp bậc</th>
                  <th className="px-4 py-3 font-medium">Kỹ năng trích xuất</th>
                  <th className="px-4 py-3 font-medium">Lương gốc</th>
                  <th className="px-4 py-3 text-right font-medium">Nguồn</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-white/[0.06]">
                {data.items.map((job) => (
                  <tr
                    key={job.job_key}
                    className="transition hover:bg-slate-50/80 dark:hover:bg-white/[0.02]"
                  >
                    <td className="px-5 py-3.5">
                      <a
                        href={job.url}
                        target="_blank"
                        rel="noreferrer"
                        className="font-semibold text-slate-900 hover:text-indigo-600 dark:text-zinc-100 dark:hover:text-indigo-400"
                      >
                        {job.title}
                      </a>
                      <div className="mt-0.5 text-[11px] text-slate-500 dark:text-zinc-400">
                        {job.company}
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="font-medium text-slate-700 dark:text-zinc-200">{job.city}</div>
                      <span
                        className={`mt-0.5 inline-flex rounded-full px-1.5 py-0.5 text-[10px] font-medium ${
                          job.is_remote
                            ? "bg-cyan-50 text-cyan-700 dark:bg-cyan-500/15 dark:text-cyan-300"
                            : "bg-slate-100 text-slate-600 dark:bg-zinc-800 dark:text-zinc-400"
                        }`}
                      >
                        {job.is_remote ? "Remote" : "On-site"}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="text-slate-700 dark:text-zinc-200">
                        {roleLabel(job.role_category)}
                      </div>
                      <div className="font-mono text-[11px] text-slate-500 dark:text-zinc-400">
                        {job.seniority_level}
                      </div>
                    </td>
                    <td className="px-4 py-3.5">
                      <div className="flex max-w-xs flex-wrap gap-1">
                        {job.skills.slice(0, 6).map((s) => (
                          <span
                            key={s}
                            className="rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[10px] text-slate-700 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-300"
                          >
                            {s}
                          </span>
                        ))}
                        {job.skills.length > 6 && (
                          <span className="px-1 text-[10px] text-slate-400">
                            +{job.skills.length - 6}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3.5 font-mono text-[11px]">
                      {job.salary_is_disclosed ? (
                        <span className="font-semibold text-emerald-700 dark:text-emerald-400">
                          {job.salary_raw}
                        </span>
                      ) : (
                        <span className="text-slate-400 dark:text-zinc-500">Thỏa thuận</span>
                      )}
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <a
                        href={job.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 font-medium text-slate-700 transition hover:border-indigo-400 hover:text-indigo-600 dark:border-white/10 dark:text-zinc-300 dark:hover:border-indigo-500/50 dark:hover:text-indigo-300"
                      >
                        {job.source}
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-10 text-center text-sm text-slate-500 dark:text-zinc-400">
            Không tìm thấy tin tuyển dụng phù hợp với bộ lọc.
          </div>
        )}

        {/* Pagination */}
        {data && data.total_pages > 1 && (
          <div className="flex items-center justify-between border-t border-slate-200/80 px-5 py-3 dark:border-white/[0.08]">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-white/10 dark:text-zinc-300 dark:hover:bg-zinc-900"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Trang trước
            </button>
            <span className="font-mono text-xs tabular-nums text-slate-500 dark:text-zinc-400">
              {page} / {data.total_pages}
            </span>
            <button
              type="button"
              disabled={page >= data.total_pages}
              onClick={() => setPage((p) => Math.min(data.total_pages, p + 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-white/10 dark:text-zinc-300 dark:hover:bg-zinc-900"
            >
              Trang sau
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
