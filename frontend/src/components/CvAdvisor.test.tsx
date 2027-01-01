import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../lib/api";
import { CvAdvisor } from "./CvAdvisor";

vi.mock("../lib/api", () => ({
  api: {
    getRagStatus: vi.fn(),
    parseCvFile: vi.fn(),
    analyzeSkillGap: vi.fn(),
  },
}));

describe("CvAdvisor pre-upload privacy notice and consent", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getRagStatus).mockResolvedValue({
      enabled: true,
      gemini_configured: true,
      qdrant_reachable: true,
      collection_name: "vn_it_jobs",
      indexed_vectors: 169,
      embedding_model: "gemini-embedding-001",
      generation_model: "gemini-3.5-flash-lite",
      detail: null,
    });
  });

  it("shows privacy warning and blocks file upload until user ticks consent", async () => {
    render(<CvAdvisor isDark={true} />);

    // Warning notice explicitly explains in-memory handling, regex limits, and Google Gemini API
    expect(screen.getByText(/Cảnh báo quyền riêng tư trước khi tải lên CV/i)).toBeInTheDocument();
    expect(screen.getByText(/Google Gemini API/i)).toBeInTheDocument();

    const consentCheckbox = screen.getByLabelText(/Tôi đã đọc cảnh báo quyền riêng tư/i);
    expect(consentCheckbox).not.toBeChecked();

    const fileInput = screen.getByLabelText(/Chọn file CV để tải lên/i);
    expect(fileInput).toBeDisabled();

    // Dropping a file before consenting shows warning and does NOT call parseCvFile
    const dropZone = screen.getByText(/Tick xác nhận quyền riêng tư ở trên/i).closest("div[aria-disabled]")!;
    const file = new File(["Python SQL Docker"], "resume.txt", { type: "text/plain" });
    fireEvent.drop(dropZone, { dataTransfer: { files: [file] } });

    expect(
      await screen.findByText(/Vui lòng đọc cảnh báo quyền riêng tư và tick xác nhận/i),
    ).toBeInTheDocument();
    expect(api.parseCvFile).not.toHaveBeenCalled();
  });

  it("enables upload and parses CV after user ticks privacy consent", async () => {
    vi.mocked(api.parseCvFile).mockResolvedValue({
      filename: "resume.pdf",
      file_type: "pdf",
      page_count: 1,
      char_count: 120,
      detected_skills: ["Python", "PostgreSQL", "Docker"],
      inferred_role_category: "data",
      redacted_text: "Data Engineer [REDACTED_EMAIL] Python PostgreSQL Docker",
    });

    render(<CvAdvisor isDark={false} />);

    const consentCheckbox = screen.getByLabelText(/Tôi đã đọc cảnh báo quyền riêng tư/i);
    fireEvent.click(consentCheckbox);
    expect(consentCheckbox).toBeChecked();

    const fileInput = screen.getByLabelText(/Chọn file CV để tải lên/i);
    expect(fileInput).toBeEnabled();

    const file = new File(["%PDF-1.4 fake"], "resume.pdf", { type: "application/pdf" });
    fireEvent.change(fileInput, { target: { files: [file] } });

    await waitFor(() => {
      expect(api.parseCvFile).toHaveBeenCalledTimes(1);
    });
    expect(await screen.findByText("resume.pdf")).toBeInTheDocument();
    expect(screen.getByText("PostgreSQL")).toBeInTheDocument();
  });
});
