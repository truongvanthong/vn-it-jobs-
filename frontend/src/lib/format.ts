export const ROLE_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Tất cả vị trí" },
  { value: "backend", label: "Backend" },
  { value: "frontend", label: "Frontend" },
  { value: "fullstack", label: "Fullstack" },
  { value: "data", label: "Data Engineering & BI" },
  { value: "ai_ml", label: "AI / Machine Learning" },
  { value: "devops_cloud", label: "DevOps & Cloud" },
  { value: "mobile", label: "Mobile" },
  { value: "embedded", label: "Embedded / IoT" },
  { value: "qa_testing", label: "QA / Testing" },
  { value: "security", label: "Security" },
  { value: "erp_sap", label: "ERP / SAP" },
  { value: "product_ba", label: "Product / BA" },
  { value: "software_general", label: "Software General" },
  { value: "other", label: "Other" },
];

export const SENIORITY_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "Tất cả cấp bậc" },
  { value: "intern", label: "Intern" },
  { value: "fresher", label: "Fresher" },
  { value: "junior", label: "Junior" },
  { value: "middle", label: "Middle" },
  { value: "senior", label: "Senior" },
  { value: "lead_manager", label: "Lead / Manager" },
  { value: "unknown", label: "Chưa rõ" },
];

export const CATEGORY_COLORS: Record<string, string> = {
  language: "#6366f1",
  devops: "#06b6d4",
  cloud: "#0ea5e9",
  database: "#10b981",
  data_engineering: "#f59e0b",
  ai_ml: "#ec4899",
  framework: "#8b5cf6",
  embedded: "#64748b",
  enterprise: "#f97316",
  testing: "#14b8a6",
};

export const TREND_LINE_COLORS = [
  "#6366f1",
  "#06b6d4",
  "#ec4899",
  "#10b981",
  "#f59e0b",
  "#8b5cf6",
  "#f43f5e",
  "#0ea5e9",
];

export function formatVnTimestamp(iso: string | null): string {
  if (!iso) return "Chưa có dữ liệu";
  try {
    return (
      new Intl.DateTimeFormat("vi-VN", {
        timeZone: "Asia/Ho_Chi_Minh",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      }).format(new Date(iso)) + " GMT+7"
    );
  } catch {
    return iso;
  }
}

export function formatVndMillions(val: number | null): string {
  if (val === null || val === undefined) return "N/A";
  return `${(val / 1_000_000).toLocaleString("vi-VN", {
    maximumFractionDigits: 1,
  })} tr VND`;
}

export function roleLabel(code: string): string {
  return ROLE_OPTIONS.find((r) => r.value === code)?.label ?? code;
}
