import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileText,
  Loader2,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { api } from "../lib/api";
import { ROLE_OPTIONS } from "../lib/format";
import type { ParsedCVResponse, RagStatusResponse, SkillGapResponse } from "../types/api";

interface CvAdvisorProps {
  isDark: boolean;
}

const DEFAULT_CV_TEXT =
  "Data Engineer có kinh nghiệm Python, SQL, PostgreSQL, FastAPI, Apache Airflow, Docker, Git và RAG. Muốn ứng tuyển vị trí Data Engineer / Backend Data tại Việt Nam.";

export function CvAdvisor({ isDark }: CvAdvisorProps) {
  const [ragStatus, setRagStatus] = useState<RagStatusResponse | null>(null);
  const [inputMode, setInputMode] = useState<"file" | "text">("file");
  const [parsedCv, setParsedCv] = useState<ParsedCVResponse | null>(null);
  const [parsingFile, setParsingFile] = useState(false);
  const [extraSkills, setExtraSkills] = useState("");
  const [manualText, setManualText] = useState(DEFAULT_CV_TEXT);
  const [showPreview, setShowPreview] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [privacyAccepted, setPrivacyAccepted] = useState(false);

  const [targetRole, setTargetRole] = useState("");
  const [remoteMode, setRemoteMode] = useState<"all" | "onsite" | "remote">("all");
  const [topK, setTopK] = useState(8);

  const [analyzing, setAnalyzing] = useState(false);
  const [result, setResult] = useState<SkillGapResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    api
      .getRagStatus()
      .then(setRagStatus)
      .catch(() => setRagStatus(null));
  }, []);

  const handleFileSelected = async (file: File) => {
    if (!privacyAccepted) {
      setError("Vui lòng đọc cảnh báo quyền riêng tư và tick xác nhận trước khi tải lên file CV.");
      return;
    }
    setError(null);
    setParsingFile(true);
    try {
      const parsed = await api.parseCvFile(file);
      setParsedCv(parsed);
      if (parsed.inferred_role_category) {
        setTargetRole(parsed.inferred_role_category);
      }
    } catch (err) {
      setParsedCv(null);
      setError(err instanceof Error ? err.message : "Không thể đọc file CV.");
    } finally {
      setParsingFile(false);
    }
  };

  const handleAnalyze = async () => {
    setError(null);
    let cvText = "";
    if (inputMode === "file") {
      if (!parsedCv) {
        setError("Vui lòng tải lên file CV (.pdf, .docx, .txt, .md) trước khi phân tích.");
        return;
      }
      cvText = parsedCv.redacted_text;
      if (extraSkills.trim()) {
        cvText = `${cvText}\n\nAdditional skills: ${extraSkills.trim()}`;
      }
    } else {
      cvText = manualText.trim();
    }

    if (cvText.length < 5) {
      setError("Vui lòng nhập ít nhất 5 ký tự mô tả kỹ năng.");
      return;
    }

    setAnalyzing(true);
    try {
      const res = await api.analyzeSkillGap({
        cv_text: cvText,
        target_role: targetRole || null,
        is_remote: remoteMode === "all" ? null : remoteMode === "remote",
        top_k: topK,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lỗi phân tích RAG.");
    } finally {
      setAnalyzing(false);
    }
  };

  const avgMatchPct = (() => {
    if (!result?.citations.length) return 0;
    const ratios = result.citations
      .filter((c) => c.job_skills.length > 0)
      .map((c) => (c.matched_skills.length / c.job_skills.length) * 100);
    if (!ratios.length) return 0;
    return Math.round(ratios.reduce((a, b) => a + b, 0) / ratios.length);
  })();

  const axisColor = isDark ? "#a1a1aa" : "#475569";
  const gridColor = isDark ? "rgba(255,255,255,0.06)" : "rgba(15,23,42,0.07)";
  const tooltipStyle = {
    backgroundColor: isDark ? "#18181b" : "#ffffff",
    borderColor: isDark ? "rgba(255,255,255,0.12)" : "#e2e8f0",
    borderRadius: "12px",
    color: isDark ? "#f4f4f5" : "#0f172a",
    fontSize: "12px",
  };

  return (
    <div className="space-y-6">
      {/* Header & Privacy Banner */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-indigo-200/80 bg-gradient-to-r from-indigo-50/80 via-white to-cyan-50/80 p-5 shadow-card dark:border-indigo-500/20 dark:from-indigo-500/10 dark:via-[#111114] dark:to-cyan-500/10 dark:shadow-card-dark">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="font-display text-lg font-bold text-slate-900 dark:text-zinc-50">
              AI CV Skill-Gap Advisor (RAG + Gemini)
            </h1>
            {ragStatus?.enabled && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-mono text-[11px] font-medium text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                {ragStatus.indexed_vectors} vectors · {ragStatus.generation_model}
              </span>
            )}
          </div>
          <p className="text-xs text-slate-600 dark:text-zinc-400">
            Tải lên file CV hoặc dán kỹ năng — hệ thống truy hồi các tin tuyển dụng thật từ Qdrant,
            tính khoảng trống kỹ năng và tạo lộ trình 2–4 tuần có trích dẫn.
          </p>
        </div>

        <div className="inline-flex items-center gap-2 rounded-xl border border-slate-200/80 bg-white/90 px-3 py-2 text-xs text-slate-700 dark:border-white/10 dark:bg-zinc-900/90 dark:text-zinc-300">
          <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-500" />
          <span>Xử lý trong bộ nhớ · Tự ẩn Email/SĐT · Không lưu DB</span>
        </div>
      </div>

      {/* Input Card */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
        {/* Segmented Mode Switcher */}
        <div className="mb-4 inline-flex rounded-xl border border-slate-200 bg-slate-100 p-1 dark:border-white/10 dark:bg-zinc-900">
          <button
            type="button"
            onClick={() => setInputMode("file")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
              inputMode === "file"
                ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-zinc-50"
                : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-100"
            }`}
          >
            <Upload className="h-3.5 w-3.5 text-indigo-500" />
            Tải file CV (PDF, DOCX, TXT, MD)
          </button>
          <button
            type="button"
            onClick={() => setInputMode("text")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
              inputMode === "text"
                ? "bg-white text-slate-900 shadow-sm dark:bg-zinc-800 dark:text-zinc-50"
                : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-100"
            }`}
          >
            <FileText className="h-3.5 w-3.5 text-cyan-500" />
            Dán kỹ năng / text trực tiếp
          </button>
        </div>

        {inputMode === "file" ? (
          <div className="space-y-4">
            {/* Pre-upload Privacy Notice & Consent */}
            <div
              role="note"
              aria-label="Cảnh báo quyền riêng tư trước khi tải CV"
              className="rounded-xl border border-amber-300/90 bg-amber-50/80 p-4 text-xs text-amber-950 dark:border-amber-500/35 dark:bg-amber-500/10 dark:text-amber-100"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
                <div className="space-y-1.5">
                  <div className="font-semibold text-amber-900 dark:text-amber-200">
                    Cảnh báo quyền riêng tư trước khi tải lên CV
                  </div>
                  <ul className="list-disc space-y-1 pl-4 leading-relaxed text-amber-900/90 dark:text-amber-100/90">
                    <li>
                      File CV chỉ được đọc trong bộ nhớ tạm để trích xuất kỹ năng và tự động ẩn
                      Email / SĐT Việt Nam; hệ thống <strong>không lưu file vào cơ sở dữ liệu</strong>.
                    </li>
                    <li>
                      Bộ lọc tự động <strong>không đảm bảo ẩn 100%</strong> mọi dữ liệu cá nhân
                      (họ tên, địa chỉ nhà, số CCCD, liên kết cá nhân, thông tin bảo mật công ty).
                    </li>
                    <li>
                      Nội dung sau khi ẩn Email/SĐT sẽ được gửi tới{" "}
                      <strong>Google Gemini API</strong> khi bạn bấm phân tích. Khuyến nghị xóa
                      thông tin nhạy cảm trước khi tải lên.
                    </li>
                  </ul>

                  <label
                    htmlFor="cv-privacy-consent"
                    className="mt-2.5 flex cursor-pointer items-start gap-2 rounded-lg border border-amber-300/70 bg-white/80 px-3 py-2 text-xs font-medium text-slate-800 dark:border-amber-500/30 dark:bg-zinc-900/80 dark:text-zinc-100"
                  >
                    <input
                      id="cv-privacy-consent"
                      type="checkbox"
                      checked={privacyAccepted}
                      onChange={(e) => {
                        setPrivacyAccepted(e.target.checked);
                        if (e.target.checked) setError(null);
                      }}
                      className="mt-0.5 h-4 w-4 shrink-0 rounded border-amber-400 text-indigo-600 accent-indigo-600 focus:ring-indigo-500"
                    />
                    <span>
                      Tôi đã đọc cảnh báo quyền riêng tư và xác nhận CV không chứa thông tin nhạy
                      cảm cần bảo mật (CCCD, địa chỉ nhà, tài liệu mật).
                    </span>
                  </label>
                </div>
              </div>
            </div>

            <div
              onDragOver={(e) => {
                e.preventDefault();
                if (privacyAccepted) setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                if (!privacyAccepted) {
                  setError(
                    "Vui lòng đọc cảnh báo quyền riêng tư và tick xác nhận trước khi tải lên file CV.",
                  );
                  return;
                }
                const dropped = e.dataTransfer.files?.[0];
                if (dropped) void handleFileSelected(dropped);
              }}
              onClick={() => {
                if (!privacyAccepted) {
                  setError(
                    "Vui lòng đọc cảnh báo quyền riêng tư và tick xác nhận trước khi tải lên file CV.",
                  );
                  return;
                }
                fileInputRef.current?.click();
              }}
              aria-disabled={!privacyAccepted}
              className={`rounded-2xl border-2 border-dashed p-7 text-center transition ${
                !privacyAccepted
                  ? "cursor-not-allowed border-slate-200 bg-slate-100/70 opacity-65 dark:border-white/10 dark:bg-zinc-900/35"
                  : dragOver
                    ? "cursor-pointer border-indigo-500 bg-indigo-50/60 dark:bg-indigo-500/10"
                    : "cursor-pointer border-slate-300 bg-slate-50/60 hover:border-indigo-400 hover:bg-indigo-50/30 dark:border-white/15 dark:bg-zinc-900/50 dark:hover:border-indigo-500/50"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,.txt,.md"
                disabled={!privacyAccepted}
                aria-label="Chọn file CV để tải lên"
                className="hidden"
                onChange={(e) => {
                  const chosen = e.target.files?.[0];
                  if (chosen) void handleFileSelected(chosen);
                }}
              />
              {parsingFile ? (
                <div className="flex flex-col items-center gap-2 text-indigo-600 dark:text-indigo-400">
                  <Loader2 className="h-7 w-7 animate-spin" />
                  <span className="text-sm font-medium">
                    Đang trích xuất CV, ẩn email/SĐT và lọc kỹ năng...
                  </span>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-2">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-400">
                    <Upload className="h-5 w-5" />
                  </div>
                  <div className="text-sm font-semibold text-slate-800 dark:text-zinc-100">
                    {privacyAccepted
                      ? "Kéo thả file CV vào đây hoặc bấm để chọn file"
                      : "Tick xác nhận quyền riêng tư ở trên để mở khóa tải file CV"}
                  </div>
                  <div className="text-xs text-slate-500 dark:text-zinc-400">
                    Hỗ trợ PDF (có text), Word (.docx kể cả bảng), TXT, MD · Tối đa 5 MB
                  </div>
                </div>
              )}
            </div>

            {parsedCv && (
              <div className="space-y-3 rounded-xl border border-emerald-200/80 bg-emerald-50/40 p-4 dark:border-emerald-500/25 dark:bg-emerald-500/5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-semibold text-emerald-800 dark:text-emerald-300">
                    <CheckCircle2 className="h-4 w-4" />
                    <span>{parsedCv.filename}</span>
                    <span className="font-mono uppercase opacity-75">
                      ({parsedCv.file_type}
                      {parsedCv.page_count ? ` · ${parsedCv.page_count} trang` : ""} ·{" "}
                      {parsedCv.char_count.toLocaleString()} ký tự)
                    </span>
                  </div>
                  {parsedCv.inferred_role_category && (
                    <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 font-mono text-[11px] font-medium text-indigo-700 dark:bg-indigo-500/20 dark:text-indigo-300">
                      Gợi ý vị trí: {parsedCv.inferred_role_category}
                    </span>
                  )}
                </div>

                <div>
                  <div className="mb-1.5 text-[11px] font-medium text-slate-600 dark:text-zinc-400">
                    Kỹ năng lọc tự động từ CV ({parsedCv.detected_skills.length}):
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {parsedCv.detected_skills.length ? (
                      parsedCv.detected_skills.map((s) => (
                        <span
                          key={s}
                          className="rounded-md border border-indigo-200 bg-white px-2 py-0.5 font-mono text-[11px] font-medium text-indigo-700 dark:border-indigo-500/30 dark:bg-zinc-900 dark:text-indigo-300"
                        >
                          {s}
                        </span>
                      ))
                    ) : (
                      <span className="text-xs text-amber-600 dark:text-amber-400">
                        Chưa lọc được kỹ năng chuẩn nào — hãy bổ sung thêm ở ô bên dưới.
                      </span>
                    )}
                  </div>
                </div>

                <input
                  type="text"
                  value={extraSkills}
                  onChange={(e) => setExtraSkills(e.target.value)}
                  placeholder="Bổ sung thêm kỹ năng hoặc mục tiêu nghề nghiệp (tùy chọn, VD: muốn làm Data Engineer, có thêm dbt, AWS)..."
                  className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 outline-none focus:border-indigo-500 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-100"
                />

                <button
                  type="button"
                  onClick={() => setShowPreview((v) => !v)}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-600 hover:text-indigo-600 dark:text-zinc-400 dark:hover:text-indigo-300"
                >
                  {showPreview ? (
                    <ChevronUp className="h-3.5 w-3.5" />
                  ) : (
                    <ChevronDown className="h-3.5 w-3.5" />
                  )}
                  Xem trước nội dung CV đã tự động ẩn Email / SĐT
                </button>
                {showPreview && (
                  <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-lg border border-slate-200 bg-white p-3 font-mono text-[11px] text-slate-700 dark:border-white/10 dark:bg-zinc-950 dark:text-zinc-300">
                    {parsedCv.redacted_text.slice(0, 3000)}
                  </pre>
                )}
              </div>
            )}
          </div>
        ) : (
          <textarea
            value={manualText}
            onChange={(e) => setManualText(e.target.value)}
            rows={5}
            placeholder="Dán kỹ năng hoặc tóm tắt CV của bạn..."
            className="w-full rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-sm text-slate-900 outline-none transition focus:border-indigo-500 focus:bg-white dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-100 dark:focus:bg-zinc-900"
          />
        )}

        {/* Controls & Submit */}
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-4">
          <div>
            <label className="mb-1 block text-[11px] font-medium text-slate-500 dark:text-zinc-400">
              Vị trí mục tiêu
            </label>
            <select
              value={targetRole}
              onChange={(e) => setTargetRole(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-800 outline-none focus:border-indigo-500 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-100"
            >
              {ROLE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-slate-500 dark:text-zinc-400">
              Hình thức làm việc
            </label>
            <select
              value={remoteMode}
              onChange={(e) => setRemoteMode(e.target.value as "all" | "onsite" | "remote")}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-800 outline-none focus:border-indigo-500 dark:border-white/10 dark:bg-zinc-900 dark:text-zinc-100"
            >
              <option value="all">Tất cả</option>
              <option value="onsite">On-site</option>
              <option value="remote">Remote</option>
            </select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] font-medium text-slate-500 dark:text-zinc-400">
              Số tin tham chiếu (Top-K): <span className="font-mono font-semibold">{topK}</span>
            </label>
            <input
              type="range"
              min={3}
              max={15}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="mt-2.5 h-2 w-full cursor-pointer appearance-none rounded-lg bg-slate-200 accent-indigo-600 dark:bg-zinc-700 dark:accent-indigo-400"
            />
          </div>

          <div className="flex items-end">
            <button
              type="button"
              disabled={analyzing || parsingFile}
              onClick={() => void handleAnalyze()}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-500 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:from-indigo-500 hover:to-cyan-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {analyzing ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Đang phân tích...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Phân tích ngay
                </>
              )}
            </button>
          </div>
        </div>

        {error && (
          <div className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300">
            {error}
          </div>
        )}
      </div>

      {/* Results Dashboard */}
      {result && (
        <div className="space-y-6">
          {/* Score Ring + Summary Row */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-12">
            <div className="flex items-center gap-4 rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card md:col-span-4 dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
              <MatchRing percent={avgMatchPct} />
              <div>
                <div className="text-xs font-medium text-slate-500 dark:text-zinc-400">
                  Độ khớp kỹ năng TB
                </div>
                <div className="font-display text-2xl font-bold tabular-nums text-slate-900 dark:text-zinc-50">
                  {avgMatchPct}%
                </div>
                <div className="text-[11px] text-slate-500 dark:text-zinc-400">
                  Trên Top {result.retrieved_count} tin phù hợp nhất
                </div>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-4 md:col-span-8">
              <StatBox label="Kỹ năng CV" value={result.cv_skills.length} tone="indigo" />
              <StatBox label="Khớp thị trường" value={result.matched_skills.length} tone="emerald" />
              <StatBox label="Còn thiếu" value={result.missing_skills.length} tone="rose" />
            </div>
          </div>

          {/* Gemini Advice + Missing Skills Chart */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card lg:col-span-7 dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="flex items-center gap-2 font-display text-base font-bold text-slate-900 dark:text-zinc-50">
                  <Sparkles className="h-4 w-4 text-indigo-500" />
                  Đề xuất & lộ trình từ Gemini
                </h2>
                <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[10px] text-slate-600 dark:bg-zinc-900 dark:text-zinc-400">
                  {result.model_used}
                </span>
              </div>
              <div className="rag-prose">
                <ReactMarkdown>{result.advice_markdown}</ReactMarkdown>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card lg:col-span-5 dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
              <h2 className="mb-1 font-display text-base font-bold text-slate-900 dark:text-zinc-50">
                Top kỹ năng còn thiếu
              </h2>
              <p className="mb-4 text-xs text-slate-500 dark:text-zinc-400">
                Tỷ lệ xuất hiện trong Top {result.retrieved_count} tin tuyển dụng tương đồng nhất
              </p>

              {result.missing_skills.length ? (
                <div className="h-[340px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={result.missing_skills.slice(0, 10)}
                      layout="vertical"
                      margin={{ top: 4, right: 16, left: 10, bottom: 4 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke={gridColor} horizontal={false} />
                      <XAxis
                        type="number"
                        domain={[0, 100]}
                        tick={{ fill: axisColor, fontSize: 11 }}
                        tickFormatter={(v: number) => `${v}%`}
                      />
                      <YAxis
                        type="category"
                        dataKey="skill_name"
                        width={96}
                        tick={{ fill: axisColor, fontSize: 12, fontWeight: 500 }}
                      />
                      <Tooltip
                        contentStyle={tooltipStyle}
                        formatter={(val: number, _n, item) => [
                          `${val}% (${item.payload.demand_count}/${result.retrieved_count} tin · ${item.payload.supporting_job_indices
                            .map((i: number) => `[${i}]`)
                            .join(" ")})`,
                          "Nhu cầu",
                        ]}
                      />
                      <Bar dataKey="demand_share_pct" fill="#f43f5e" radius={[0, 6, 6, 0]} maxBarSize={20} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="rounded-xl bg-emerald-50 p-4 text-xs text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">
                  Tuyệt vời — CV của bạn đã bao phủ toàn bộ kỹ năng chính trong các tin tuyển dụng
                  phù hợp nhất!
                </div>
              )}
            </div>
          </div>

          {/* Cited Jobs Grid */}
          <div>
            <h2 className="mb-3 font-display text-base font-bold text-slate-900 dark:text-zinc-50">
              Căn cứ trích dẫn từ tin tuyển dụng thật ({result.citations.length})
            </h2>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {result.citations.map((c) => (
                <div
                  key={c.job_key}
                  className="flex flex-col justify-between rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card transition hover:border-indigo-400/60 dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark dark:hover:border-indigo-500/40"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-start gap-2">
                        <span className="mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-indigo-600 font-mono text-[11px] font-bold text-white">
                          {c.index}
                        </span>
                        <div>
                          <a
                            href={c.url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-sm font-semibold text-slate-900 hover:text-indigo-600 dark:text-zinc-100 dark:hover:text-indigo-400"
                          >
                            {c.title}
                          </a>
                          <div className="text-xs text-slate-500 dark:text-zinc-400">
                            {c.company} · {c.city} · {c.is_remote ? "Remote" : "On-site"}
                          </div>
                        </div>
                      </div>
                      <span className="shrink-0 rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-700 dark:bg-zinc-900 dark:text-zinc-300">
                        {Math.round(c.similarity_score * 100)}% match
                      </span>
                    </div>

                    <div className="mt-3 space-y-2">
                      {c.matched_skills.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1">
                          <span className="mr-1 text-[10px] font-semibold uppercase text-emerald-600 dark:text-emerald-400">
                            Đã có:
                          </span>
                          {c.matched_skills.map((s) => (
                            <span
                              key={s}
                              className="rounded-md bg-emerald-50 px-1.5 py-0.5 font-mono text-[10px] font-medium text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300"
                            >
                              {s}
                            </span>
                          ))}
                        </div>
                      )}
                      {c.missing_skills.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1">
                          <span className="mr-1 text-[10px] font-semibold uppercase text-rose-600 dark:text-rose-400">
                            Thiếu:
                          </span>
                          {c.missing_skills.map((s) => (
                            <span
                              key={s}
                              className="rounded-md bg-rose-50 px-1.5 py-0.5 font-mono text-[10px] font-medium text-rose-700 dark:bg-rose-500/15 dark:text-rose-300"
                            >
                              {s}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5 text-[11px] dark:border-white/[0.06]">
                    <span className="font-mono text-slate-400 dark:text-zinc-500">
                      {c.source} · {c.seniority_level}
                    </span>
                    <a
                      href={c.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                    >
                      Xem tin gốc
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function MatchRing({ percent }: { percent: number }) {
  const radius = 28;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (Math.min(100, Math.max(0, percent)) / 100) * circumference;

  return (
    <svg className="h-16 w-16 shrink-0 -rotate-90" viewBox="0 0 68 68">
      <circle
        cx="34"
        cy="34"
        r={radius}
        fill="none"
        stroke="currentColor"
        strokeWidth="6"
        className="text-slate-200 dark:text-zinc-800"
      />
      <circle
        cx="34"
        cy="34"
        r={radius}
        fill="none"
        stroke="url(#matchGrad)"
        strokeWidth="6"
        strokeLinecap="round"
        strokeDasharray={circumference}
        strokeDashoffset={offset}
      />
      <defs>
        <linearGradient id="matchGrad" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#6366f1" />
          <stop offset="100%" stopColor="#10b981" />
        </linearGradient>
      </defs>
    </svg>
  );
}

function StatBox({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: "indigo" | "emerald" | "rose";
}) {
  const colors = {
    indigo: "text-indigo-600 dark:text-indigo-400",
    emerald: "text-emerald-600 dark:text-emerald-400",
    rose: "text-rose-600 dark:text-rose-400",
  };
  return (
    <div className="flex flex-col justify-center rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card dark:border-white/[0.08] dark:bg-[#111114] dark:shadow-card-dark">
      <span className="text-xs font-medium text-slate-500 dark:text-zinc-400">{label}</span>
      <span className={`mt-1 font-display text-3xl font-bold tabular-nums ${colors[tone]}`}>
        {value}
      </span>
    </div>
  );
}
