import { useMemo } from "react";
import {
  Briefcase,
  DollarSign,
  Filter,
  Globe2,
  MapPin,
  RotateCcw,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  CATEGORY_COLORS,
  formatVndMillions,
  ROLE_OPTIONS,
  TREND_LINE_COLORS,
} from "../lib/format";
import type {
  LocationsStatsResponse,
  MarketFilters,
  SalaryStatsResponse,
  SkillsStatsResponse,
} from "../types/api";

interface MarketOverviewProps {
  filters: MarketFilters;
  onFiltersChange: (next: MarketFilters) => void;
  skillsData: SkillsStatsResponse | null;
  salaryData: SalaryStatsResponse | null;
  locationsData: LocationsStatsResponse | null;
  loading: boolean;
  isDark: boolean;
}

export function MarketOverview({
  filters,
  onFiltersChange,
  skillsData,
  salaryData,
  locationsData,
  loading,
  isDark,
}: MarketOverviewProps) {
  const axisColor = isDark ? "#a1a1aa" : "#475569";
  const gridColor = isDark ? "rgba(255,255,255,0.06)" : "rgba(15,23,42,0.07)";
  const tooltipStyle = {
    backgroundColor: isDark ? "#18181b" : "#ffffff",
    borderColor: isDark ? "rgba(255,255,255,0.12)" : "#e2e8f0",
    borderRadius: "12px",
    color: isDark ? "#f4f4f5" : "#0f172a",
    fontSize: "12px",
    boxShadow: "0 10px 30px -10px rgba(0,0,0,0.3)",
  };

  // Pivot weekly trends into Recharts rows: [{ week: '2026-12-28', Python: 8, Git: 7, ... }]
  const { trendRows, trendSkills } = useMemo(() => {
    if (!skillsData?.weekly_trends?.length) {
      return { trendRows: [], trendSkills: [] as string[] };
    }
    const topNames = skillsData.top_skills.slice(0, 6).map((s) => s.skill_name);
    const byWeek = new Map<string, Record<string, string | number>>();
    for (const item of skillsData.weekly_trends) {
      if (!topNames.includes(item.skill_name)) continue;
      const existing = byWeek.get(item.week_start_date) ?? { week: item.week_start_date };
      existing[item.skill_name] = item.job_count;
      byWeek.set(item.week_start_date, existing);
    }
    const sortedWeeks = Array.from(byWeek.values())
      .sort((a, b) => String(a.week).localeCompare(String(b.week)))
      .slice(-14);
    return { trendRows: sortedWeeks, trendSkills: topNames };
  }, [skillsData]);

  const topSkill = skillsData?.top_skills?.[0];
  const hasActiveFilter =
    filters.country !== "" || filters.remoteMode !== "all" || filters.roleCategory !== "";

  return (
    <div className="space-y-6">
      {/* Filter Bar */}
      <section className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200/80 bg-white p-3.5 shadow-card dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 px-1 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-zinc-400">
            <Filter className="h-3.5 w-3.5 text-indigo-500" />
            Bộ lọc
          </span>

          <select
            value={filters.country}
            onChange={(e) => onFiltersChange({ ...filters, country: e.target.value })}
            className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-800 outline-none transition focus:border-indigo-500 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-100"
          >
            <option value="">Tất cả khu vực</option>
            <option value="Vietnam">Vietnam</option>
            <option value="Global/APAC">Global / APAC</option>
          </select>

          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 dark:border-white/10 dark:bg-zinc-900">
            {(
              [
                ["all", "Tất cả"],
                ["onsite", "On-site"],
                ["remote", "Remote"],
              ] as const
            ).map(([val, lbl]) => (
              <button
                key={val}
                type="button"
                onClick={() => onFiltersChange({ ...filters, remoteMode: val })}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  filters.remoteMode === val
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-100"
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          <select
            value={filters.roleCategory}
            onChange={(e) => onFiltersChange({ ...filters, roleCategory: e.target.value })}
            className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-800 outline-none transition focus:border-indigo-500 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-100"
          >
            {ROLE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        {hasActiveFilter && (
          <button
            type="button"
            onClick={() =>
              onFiltersChange({ country: "", remoteMode: "all", roleCategory: "" })
            }
            className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Đặt lại
          </button>
        )}
      </section>

      {/* KPI Bento Row */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Tin IT hợp lệ"
          value={loading ? "—" : `${salaryData?.total_jobs ?? 0}`}
          sub="Đã khử trùng chéo nguồn"
          icon={Briefcase}
          accent="indigo"
        />
        <KpiCard
          label="Tin có công bố lương"
          value={
            loading
              ? "—"
              : `${salaryData?.disclosed_count ?? 0} / ${salaryData?.total_jobs ?? 0}`
          }
          sub={
            salaryData
              ? `${salaryData.disclosed_pct.toFixed(1)}% có mức lương rõ ràng`
              : "Đang tải..."
          }
          icon={DollarSign}
          accent="emerald"
        />
        <KpiCard
          label="Địa điểm chuẩn hóa"
          value={loading ? "—" : `${locationsData?.locations.length ?? 0}`}
          sub="Gom từ 21 biến thể thành phố thô"
          icon={MapPin}
          accent="cyan"
        />
        <KpiCard
          label="Kỹ năng #1 thị trường"
          value={loading ? "—" : topSkill?.skill_name ?? "N/A"}
          sub={
            topSkill
              ? `${topSkill.job_count} tin (${topSkill.share_pct}% nhu cầu)`
              : "Không có dữ liệu"
          }
          icon={Sparkles}
          accent="pink"
        />
      </section>

      {/* Row 1: Top Skills + Weekly Trends */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Top Skills */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card lg:col-span-6 dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-base font-bold text-slate-900 dark:text-zinc-50">
                Top kỹ năng được yêu cầu nhiều nhất
              </h2>
              <p className="text-xs text-slate-500 dark:text-zinc-400">
                Trích xuất bằng từ điển YAML chuẩn hóa (tách Java/JS, C/C++/C#, R, Go)
              </p>
            </div>
          </div>

          {skillsData?.top_skills?.length ? (
            <div className="h-[390px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={skillsData.top_skills.slice(0, 12)}
                  layout="vertical"
                  margin={{ top: 4, right: 20, left: 16, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke={gridColor} horizontal={false} />
                  <XAxis type="number" tick={{ fill: axisColor, fontSize: 11 }} />
                  <YAxis
                    type="category"
                    dataKey="skill_name"
                    width={102}
                    tick={{ fill: axisColor, fontSize: 12, fontWeight: 500 }}
                  />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    formatter={(value: number, _name, item) => [
                      `${value} tin (${item.payload.share_pct}%)`,
                      item.payload.skill_category,
                    ]}
                  />
                  <Bar dataKey="job_count" radius={[0, 6, 6, 0]} maxBarSize={22}>
                    {skillsData.top_skills.slice(0, 12).map((entry) => (
                      <Cell
                        key={entry.skill_name}
                        fill={CATEGORY_COLORS[entry.skill_category] ?? "#6366f1"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyChart message="Chưa có dữ liệu kỹ năng cho bộ lọc hiện tại." />
          )}
        </div>

        {/* Weekly Trends */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card lg:col-span-6 dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 font-display text-base font-bold text-slate-900 dark:text-zinc-50">
                <TrendingUp className="h-4 w-4 text-indigo-500" />
                Xu hướng kỹ năng theo tuần
              </h2>
              <p className="text-xs text-slate-500 dark:text-zinc-400">
                Số lượng tin theo tuần đăng (<code>week_start_date</code>) của Top 6 kỹ năng
              </p>
            </div>
          </div>

          {trendRows.length ? (
            <div className="h-[390px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trendRows} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                  <XAxis
                    dataKey="week"
                    tick={{ fill: axisColor, fontSize: 11 }}
                    tickFormatter={(v: string) => v.slice(5)}
                  />
                  <YAxis tick={{ fill: axisColor, fontSize: 11 }} allowDecimals={false} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                  {trendSkills.map((skill, idx) => (
                    <Line
                      key={skill}
                      type="monotone"
                      dataKey={skill}
                      stroke={TREND_LINE_COLORS[idx % TREND_LINE_COLORS.length]}
                      strokeWidth={2.2}
                      dot={{ r: 3 }}
                      activeDot={{ r: 5 }}
                      connectNulls
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <EmptyChart message="Chưa có đủ dữ liệu tuần cho bộ lọc hiện tại." />
          )}
        </div>
      </section>

      {/* Row 2: Locations + Salary Distribution */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Locations */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card lg:col-span-7 dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="flex items-center gap-2 font-display text-base font-bold text-slate-900 dark:text-zinc-50">
                <Globe2 className="h-4 w-4 text-cyan-500" />
                Phân bố theo địa điểm
              </h2>
              <p className="text-xs text-slate-500 dark:text-zinc-400">
                Chuẩn hóa qua bảng ánh xạ <code>dbt/seeds/location_aliases.csv</code>
              </p>
            </div>
          </div>

          {locationsData?.locations?.length ? (
            <div className="space-y-4">
              <div className="h-[220px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={locationsData.locations}
                    layout="vertical"
                    margin={{ top: 0, right: 20, left: 16, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke={gridColor} horizontal={false} />
                    <XAxis type="number" tick={{ fill: axisColor, fontSize: 11 }} />
                    <YAxis
                      type="category"
                      dataKey="city"
                      width={145}
                      tick={{ fill: axisColor, fontSize: 12 }}
                    />
                    <Tooltip
                      contentStyle={tooltipStyle}
                      formatter={(val: number, _n, item) => [
                        `${val} tin (${item.payload.share_pct}%)`,
                        item.payload.is_remote ? "Remote" : "On-site",
                      ]}
                    />
                    <Bar dataKey="job_count" radius={[0, 6, 6, 0]} maxBarSize={20}>
                      {locationsData.locations.map((loc) => (
                        <Cell
                          key={`${loc.city}-${loc.is_remote}`}
                          fill={loc.is_remote ? "#06b6d4" : "#6366f1"}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500 dark:border-white/10 dark:text-zinc-400">
                      <th className="py-2 font-medium">Địa điểm</th>
                      <th className="py-2 font-medium">Vùng</th>
                      <th className="py-2 font-medium">Hình thức</th>
                      <th className="py-2 text-right font-medium">Số tin</th>
                      <th className="py-2 text-right font-medium">Tỷ lệ</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-white/[0.06]">
                    {locationsData.locations.map((loc) => (
                      <tr key={`${loc.city}-${loc.country}-${loc.is_remote}`}>
                        <td className="py-2 font-medium text-slate-800 dark:text-zinc-100">
                          {loc.city}
                        </td>
                        <td className="py-2 text-slate-500 dark:text-zinc-400">{loc.region}</td>
                        <td className="py-2">
                          <span
                            className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                              loc.is_remote
                                ? "bg-cyan-50 text-cyan-700 dark:bg-cyan-500/15 dark:text-cyan-300"
                                : "bg-indigo-50 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300"
                            }`}
                          >
                            {loc.is_remote ? "Remote" : "On-site"}
                          </span>
                        </td>
                        <td className="py-2 text-right font-mono tabular-nums text-slate-800 dark:text-zinc-200">
                          {loc.job_count}
                        </td>
                        <td className="py-2 text-right font-mono tabular-nums text-slate-500 dark:text-zinc-400">
                          {loc.share_pct.toFixed(1)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <EmptyChart message="Không có dữ liệu địa điểm." />
          )}
        </div>

        {/* Salary Distribution (MUST always display disclosed count!) */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card lg:col-span-5 dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
          <div className="mb-3">
            <h2 className="flex items-center gap-2 font-display text-base font-bold text-slate-900 dark:text-zinc-50">
              <DollarSign className="h-4 w-4 text-emerald-500" />
              Phân bố mức lương (VND/tháng)
            </h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-zinc-400">
              Tin &ldquo;Thỏa thuận&rdquo; / không công bố là{" "}
              <code className="font-mono text-[11px]">NULL</code>, không tính bằng 0.
            </p>
          </div>

          {/* Mandatory Disclosed Sample Badge */}
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200/80 bg-amber-50/70 px-3 py-2 text-xs text-amber-900 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-200">
            <span>
              <strong>Cỡ mẫu công bố lương:</strong>{" "}
              <span className="font-mono tabular-nums">
                {salaryData?.disclosed_count ?? 0} / {salaryData?.total_jobs ?? 0} tin (
                {salaryData?.disclosed_pct?.toFixed(1) ?? "0.0"}%)
              </span>
            </span>
            <span className="font-mono text-[11px] opacity-80">
              FX: {salaryData?.fx_rate_date ?? "N/A"}
            </span>
          </div>

          {salaryData && salaryData.disclosed_count > 0 ? (
            <div className="space-y-4">
              <div className="grid grid-cols-3 gap-2.5">
                <div className="rounded-xl border border-slate-200/80 bg-slate-50/80 p-3 dark:border-white/[0.06] dark:bg-zinc-900/70">
                  <div className="text-[11px] text-slate-500 dark:text-zinc-400">Tối thiểu</div>
                  <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-slate-900 dark:text-zinc-100">
                    {formatVndMillions(salaryData.overall_summary.min_vnd_monthly)}
                  </div>
                </div>
                <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/70 p-3 dark:border-emerald-500/20 dark:bg-emerald-500/10">
                  <div className="text-[11px] text-emerald-700 dark:text-emerald-300">Trung vị</div>
                  <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-emerald-900 dark:text-emerald-100">
                    {formatVndMillions(salaryData.overall_summary.median_vnd_monthly)}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200/80 bg-slate-50/80 p-3 dark:border-white/[0.06] dark:bg-zinc-900/70">
                  <div className="text-[11px] text-slate-500 dark:text-zinc-400">Tối đa</div>
                  <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-slate-900 dark:text-zinc-100">
                    {formatVndMillions(salaryData.overall_summary.max_vnd_monthly)}
                  </div>
                </div>
              </div>

              <div className="space-y-2.5">
                {salaryData.disclosed_jobs.slice(0, 6).map((job) => (
                  <div
                    key={job.job_key}
                    className="rounded-xl border border-slate-200/80 p-3 dark:border-white/[0.07] dark:bg-zinc-900/50"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-semibold text-slate-900 dark:text-zinc-100">
                          {job.title}
                        </div>
                        <div className="text-[11px] text-slate-500 dark:text-zinc-400">
                          {job.company} · {job.city} · {job.source}
                        </div>
                      </div>
                      <span className="shrink-0 rounded-md bg-emerald-50 px-2 py-0.5 font-mono text-[11px] font-semibold text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
                        {formatVndMillions(job.salary_mid_vnd_monthly)}
                      </span>
                    </div>
                    <div className="mt-1.5 font-mono text-[11px] text-slate-500 dark:text-zinc-400">
                      Gốc: {job.salary_raw}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-300 p-6 text-center text-xs text-slate-500 dark:border-white/10 dark:text-zinc-400">
              Hiện có <strong>0 / {salaryData?.total_jobs ?? 0} tin</strong> công bố lương trong bộ
              lọc này (các tập đoàn FDI trên SmartRecruiters và Greenhouse thường ẩn mức lương trên ATS công
              khai).
            </div>
          )}
        </div>
      </section>
    </div>
  );
}

function KpiCard({
  label,
  value,
  sub,
  icon: Icon,
  accent,
}: {
  label: string;
  value: string;
  sub: string;
  icon: typeof Briefcase;
  accent: "indigo" | "emerald" | "cyan" | "pink";
}) {
  const accentStyles = {
    indigo: "bg-indigo-50 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-400",
    emerald: "bg-emerald-50 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-400",
    cyan: "bg-cyan-50 text-cyan-600 dark:bg-cyan-500/15 dark:text-cyan-400",
    pink: "bg-pink-50 text-pink-600 dark:bg-pink-500/15 dark:text-pink-400",
  };
  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card transition hover:border-indigo-300/60 dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark dark:hover:border-indigo-500/30">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-slate-500 dark:text-zinc-400">{label}</span>
        <span className={`flex h-8 w-8 items-center justify-center rounded-lg ${accentStyles[accent]}`}>
          <Icon className="h-4 w-4" />
        </span>
      </div>
      <div className="mt-2 font-display text-2xl font-bold tracking-tight tabular-nums text-slate-900 dark:text-zinc-50">
        {value}
      </div>
      <div className="mt-1 text-xs text-slate-500 dark:text-zinc-400">{sub}</div>
    </div>
  );
}

function EmptyChart({ message }: { message: string }) {
  return (
    <div className="flex h-[280px] items-center justify-center rounded-xl border border-dashed border-slate-200 text-xs text-slate-500 dark:border-white/10 dark:text-zinc-400">
      {message}
    </div>
  );
}
