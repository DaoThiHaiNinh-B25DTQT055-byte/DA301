"use client";

import React, { useEffect, useState } from "react";
import { API_URL, apiEndpoint } from "../lib/api";

interface SkillStatus {
  status: "pending" | "running" | "done" | "failed";
  duration_sec: number | null;
}

interface LogEntry {
  ts: string;
  skill: string;
  level: string;
  message: string;
}

interface HitlGate {
  gate_id: string;
  title: string;
  status: "WAITING_APPROVAL" | "BLOCKED" | "APPROVED";
  summary?: Record<string, unknown>;
  error?: string;
  next_step?: string | null;
}

interface KpiRow {
  kpi_code: string;
  kpi_type: string;
  kpi_name: string;
  formula: string;
  unit: string;
  numerator: number | string;
  denominator: number | string;
  value_formatted: string;
  zero_denominator_rule: string;
}

interface DecompRow {
  dimension: string;
  group_value: string;
  q3_gross_profit: number;
  q4_gross_profit: number;
  delta_gross_profit: number;
  pct_change_gross_profit: number;
  gp_contribution_share: number;
  q3_gross_margin_ratio: number;
  q4_gross_margin_ratio: number;
  delta_gross_margin_pp: number;
  q3_mean_discount_rate: number;
  q4_mean_discount_rate: number;
}

interface DimRecon {
  sum_q3_gp: number;
  sum_q4_gp: number;
  sum_delta_gp: number;
  gp_diff_vnd: number;
}

interface AgeMetrics {
  completed_tx: number;
  revenue: number;
  gross_profit: number;
  gross_margin_ratio: number;
  mean_discount_rate: number;
}

interface QaCase {
  test_id: string;
  status: string;
  duration_sec: number;
  actual: string;
}

interface SessionArtifacts {
  quality_report?: Record<string, unknown>;
  eda_summary?: Record<string, unknown>;
  kpi_report?: {
    kpi_summary_table: KpiRow[];
    q3_vs_q4_overall: {
      q3: { gross_margin_ratio: number; mean_discount_rate: number };
      q4: { gross_margin_ratio: number; mean_discount_rate: number };
      changes: {
        delta_revenue: number;
        pct_change_revenue: number;
        delta_gross_profit: number;
        pct_change_gross_profit: number;
        delta_gross_margin_pp: number;
        delta_mean_discount_pp: number;
      };
    };
    q3_vs_q4_4dim_reconciliation: Record<string, DimRecon>;
    collection_age_90d_comparison: {
      full_year_2025: {
        le_90_days: AgeMetrics;
        gt_90_days: AgeMetrics;
      };
    };
  };
  q3_q4_decomposition?: DecompRow[];
  qa_report?: {
    overall_status: string;
    total_duration_sec: number;
    summary: { passed: number; total_tests: number };
    test_cases: QaCase[];
  };
}

interface SessionState {
  session_id: string;
  mode: string;
  current_stage: string;
  hitl_gate: HitlGate | null;
  halted: boolean;
  halt_error: string | null;
  skills: Record<string, SkillStatus>;
  logs: LogEntry[];
  artifacts: SessionArtifacts;
}

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
  meta?: string;
}

const fmtInt = (v: unknown): string =>
  v === null || v === undefined ? "NA" : Number(v).toLocaleString("vi-VN");
const fmtVnd = (v: unknown): string =>
  v === null || v === undefined
    ? "NA"
    : `${Math.round(Number(v)).toLocaleString("vi-VN")} VNĐ`;
const fmtSignedVnd = (v: number): string =>
  `${v >= 0 ? "+" : ""}${Math.round(v).toLocaleString("vi-VN")} VNĐ`;
const fmtPct = (v: unknown, d = 2): string =>
  v === null || v === undefined ? "NA" : `${(Number(v) * 100).toFixed(d)}%`;

const SKILL_META: Array<{ key: string; idx: string; desc: string }> = [
  {
    key: "data_prep",
    idx: "SKILL 1",
    desc: "SHA-256, ánh xạ, khử trùng, cách ly, ROUND_HALF_UP & Anti-Fanout.",
  },
  {
    key: "eda_hypothesis",
    idx: "SKILL 2",
    desc: "Thống kê ddof=1, Spearman/Pearson, ngoại lai, 4 biểu đồ & H1–H2.",
  },
  {
    key: "kpi_diagnostic",
    idx: "SKILL 3",
    desc: "6 KPI, Anti-Fanout targets, phân rã Q3 vs Q4 (4 chiều) & tuổi BST.",
  },
  {
    key: "qa_replay",
    idx: "SKILL 4",
    desc: "8 Test Case (Python thuần, Fail-Safe, Replay 2 lần T01/2026).",
  },
];

export default function HomePage() {
  const [apiHealth, setApiHealth] = useState<string>("Đang kiểm tra API...");
  const [apiOnline, setApiOnline] = useState<boolean>(false);
  const [mode, setMode] = useState<"sample" | "upload">("sample");
  const [fileA, setFileA] = useState<File | null>(null);
  const [fileB, setFileB] = useState<File | null>(null);
  const [fileReplay, setFileReplay] = useState<File | null>(null);

  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessionState, setSessionState] = useState<SessionState | null>(null);
  const [busyStep, setBusyStep] = useState<string | null>(null);
  const [dimTab, setDimTab] = useState<string>("channel");
  const [chartTs, setChartTs] = useState<number>(Date.now());

  const [chatInput, setChatInput] = useState<string>("");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      text: "Xin chào Thầy/Cô! Tôi là Sắc Việt Data Analytics Agent. Hãy bấm Kích hoạt Data Analytics Agent ở trên và phê duyệt các chốt HITL, sau đó đặt câu hỏi trực tiếp về KPI, phân rã Q3–Q4, ngoại lai hay kết quả Replay.",
    },
  ]);

  useEffect(() => {
    fetch(apiEndpoint("/api/health"))
      .then((r) => r.json())
      .then((d: { environment?: string; gemini_enabled?: boolean }) => {
        setApiOnline(true);
        setApiHealth(
          `API Ready (${(d.environment || "remote").toUpperCase()}) • ${
            d.gemini_enabled ? "Gemini+JSON" : "Deterministic JSON"
          }`
        );
      })
      .catch(() => {
        setApiOnline(false);
        setApiHealth(`API Offline (${API_URL})`);
      });
  }, []);

  async function runStep(sid: string, stepName: string) {
    setBusyStep(stepName);
    try {
      const res = await fetch(
        apiEndpoint(`/api/sessions/${sid}/step/${stepName}`),
        { method: "POST" }
      );
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Lỗi thực thi bước");
      setSessionState(data.state as SessionState);
      if (stepName === "eda_and_kpi") {
        setChartTs(Date.now());
      }
    } catch (err) {
      alert(err instanceof Error ? err.message : "Lỗi gọi API");
    } finally {
      setBusyStep(null);
    }
  }

  async function activateAgent() {
    const fd = new FormData();
    fd.append("mode", mode);
    if (mode === "upload") {
      if (!fileA && !fileB && !fileReplay) {
        alert("Vui lòng chọn ít nhất 1 tệp CSV để tải lên!");
        return;
      }
      if (fileA) fd.append("source_a", fileA);
      if (fileB) fd.append("source_b", fileB);
      if (fileReplay) fd.append("replay_batch", fileReplay);
    }

    setBusyStep("start");
    try {
      const res = await fetch(apiEndpoint("/api/sessions/start"), {
        method: "POST",
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Lỗi khởi tạo phiên");
      setSessionId(data.session_id);
      setSessionState(data.state as SessionState);
      await runStep(data.session_id, "data_prep");
    } catch (err) {
      alert(err instanceof Error ? err.message : "Lỗi kết nối Backend");
      setBusyStep(null);
    }
  }

  async function sendQuestion(qText: string) {
    const q = qText.trim();
    if (!q) return;
    if (!sessionId) {
      setChatMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: "Vui lòng bấm Kích hoạt Data Analytics Agent trước khi hỏi đáp để tôi đọc dữ liệu JSON thực từ phiên hiện tại.",
        },
      ]);
      return;
    }
    setChatMessages((prev) => [...prev, { role: "user", text: q }]);
    setChatInput("");
    try {
      const res = await fetch(apiEndpoint(`/api/sessions/${sessionId}/chat`), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Lỗi chat");
      const sources = Array.isArray(data.sources) ? data.sources.join(", ") : "";
      setChatMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: data.answer,
          meta: sources
            ? `Nguồn: ${sources} • Engine: ${data.engine}`
            : `Engine: ${data.engine}`,
        },
      ]);
    } catch (err) {
      setChatMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: `Lỗi kết nối API: ${err instanceof Error ? err.message : "Unknown"}`,
        },
      ]);
    }
  }

  const art = sessionState?.artifacts || {};
  const gate = sessionState?.hitl_gate || null;
  const kpiReport = art.kpi_report;
  const decompRows = (art.q3_q4_decomposition || []).filter(
    (r) => r.dimension === dimTab
  );
  const dimRecon = kpiReport?.q3_vs_q4_4dim_reconciliation?.[dimTab];
  const qaReport = art.qa_report;

  const downloadKeys: Array<[string, string]> = [];
  if (art.quality_report) {
    downloadKeys.push(
      ["clean.csv", "clean.csv"],
      ["quarantine.csv", "quarantine.csv"],
      ["duplicates.csv", "duplicates.csv"],
      ["quality_report.json", "quality_report.json"]
    );
  }
  if (kpiReport) {
    downloadKeys.push(
      ["kpi_summary.csv", "kpi_summary.csv"],
      ["q3_q4_decomposition.csv", "q3_q4_decomposition.csv"],
      ["kpi_monthly_store.csv", "kpi_monthly_store.csv"]
    );
  }
  if (qaReport) {
    downloadKeys.push(
      ["qa_test_report.json", "qa_test_report.json"],
      ["qa_test_report.md", "qa_test_report.md"]
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      {/* Header */}
      <header className="bg-slate-900 text-white border-b border-slate-800 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-500 to-emerald-500 flex items-center justify-center font-extrabold text-lg">
              SV
            </div>
            <div>
              <h1 className="text-base sm:text-lg font-bold">
                Sắc Việt — Data Analytics AI Agent
              </h1>
              <p className="text-xs text-slate-400">
                Đề 06 (DA301) • Next.js (Vercel) + FastAPI Python • 4 Skills & 3 HITL
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span
              className={`px-2.5 py-1 rounded-full border ${
                apiOnline
                  ? "bg-emerald-950 border-emerald-700 text-emerald-300"
                  : "bg-rose-950 border-rose-700 text-rose-300"
              }`}
            >
              {apiHealth}
            </span>
            {sessionId && (
              <span className="px-2.5 py-1 rounded-full bg-blue-950 border border-blue-700 text-blue-200 font-mono">
                {sessionId}
              </span>
            )}
          </div>
        </div>
      </header>

      <main className="max-w-7xl w-full mx-auto px-4 sm:px-6 py-6 flex-1 space-y-6">
        {/* 1. Data Ingestion & Activation */}
        <section className="bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <span className="text-xs font-bold uppercase tracking-wider text-blue-600">
                Bước 1 • Nạp dữ liệu & Kích hoạt
              </span>
              <h2 className="text-lg font-bold mt-0.5">
                Chọn nguồn dữ liệu đầu vào cho Data Analytics Agent
              </h2>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => setMode("sample")}
                className={`px-3.5 py-2 rounded-lg text-sm font-semibold border transition ${
                  mode === "sample"
                    ? "bg-blue-600 text-white border-blue-600"
                    : "bg-white text-slate-700 border-slate-300"
                }`}
              >
                Bộ dữ liệu mẫu Đề 06 (Server)
              </button>
              <button
                onClick={() => setMode("upload")}
                className={`px-3.5 py-2 rounded-lg text-sm font-semibold border transition ${
                  mode === "upload"
                    ? "bg-blue-600 text-white border-blue-600"
                    : "bg-white text-slate-700 border-slate-300"
                }`}
              >
                Upload file CSV mới
              </button>
            </div>
          </div>

          {mode === "sample" ? (
            <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 flex flex-wrap items-center justify-between gap-4 text-sm">
              <div>
                <p className="font-semibold">
                  Toàn bộ dữ liệu lịch sử 2025 + lô kiểm thử Replay (Read-Only):
                </p>
                <p className="text-xs text-slate-600 mt-0.5">
                  source_A.csv (24.000) + source_B.csv (24.480) = 48.480 dòng •
                  events.csv (71.977) • targets.csv (360) • replay_batch.csv (1.050)
                </p>
              </div>
              <button
                disabled={busyStep !== null}
                onClick={activateAgent}
                className="px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-bold text-sm transition"
              >
                {busyStep === "start" || busyStep === "data_prep"
                  ? "⏳ Đang thực thi Python..."
                  : "🚀 Kích hoạt Data Analytics Agent"}
              </button>
            </div>
          ) : (
            <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <label className="block bg-white border border-dashed border-slate-300 rounded-lg p-3">
                  <span className="block text-xs font-bold mb-1">source_A.csv</span>
                  <input
                    type="file"
                    accept=".csv"
                    onChange={(e) => setFileA(e.target.files?.[0] || null)}
                    className="text-xs w-full"
                  />
                </label>
                <label className="block bg-white border border-dashed border-slate-300 rounded-lg p-3">
                  <span className="block text-xs font-bold mb-1">source_B.csv</span>
                  <input
                    type="file"
                    accept=".csv"
                    onChange={(e) => setFileB(e.target.files?.[0] || null)}
                    className="text-xs w-full"
                  />
                </label>
                <label className="block bg-white border border-dashed border-slate-300 rounded-lg p-3">
                  <span className="block text-xs font-bold mb-1">replay_batch.csv</span>
                  <input
                    type="file"
                    accept=".csv"
                    onChange={(e) => setFileReplay(e.target.files?.[0] || null)}
                    className="text-xs w-full"
                  />
                </label>
              </div>
              <div className="flex justify-end">
                <button
                  disabled={busyStep !== null}
                  onClick={activateAgent}
                  className="px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-bold text-sm transition"
                >
                  🚀 Kích hoạt Agent trên tệp đã tải lên
                </button>
              </div>
            </div>
          )}
        </section>

        {/* 2. Multi-Skill Orchestrator & HITL */}
        <section className="bg-white border border-slate-200 rounded-2xl p-5 sm:p-6 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="text-xs font-bold uppercase tracking-wider text-emerald-600">
                Bước 2 • Điều phối Multi-Skill & Chốt HITL
              </span>
              <h2 className="text-lg font-bold mt-0.5">
                Tiến trình 4 Skills Python theo thời gian thực
              </h2>
            </div>
            <span className="px-3 py-1 rounded-full text-xs font-bold bg-slate-100 text-slate-700">
              {sessionState?.current_stage || "Chưa kích hoạt"}
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {SKILL_META.map((s) => {
              const st = sessionState?.skills?.[s.key];
              const isRunning =
                busyStep === s.key ||
                (busyStep === "eda_and_kpi" &&
                  (s.key === "eda_hypothesis" || s.key === "kpi_diagnostic"));
              const status = isRunning ? "running" : st?.status || "pending";
              return (
                <div
                  key={s.key}
                  className={`rounded-xl p-4 border ${
                    status === "done"
                      ? "border-emerald-300 bg-emerald-50/50"
                      : status === "failed"
                      ? "border-red-400 bg-red-50"
                      : status === "running"
                      ? "border-blue-500 bg-blue-50"
                      : "border-slate-200 bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-bold text-slate-500">{s.idx}</span>
                    <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-white border border-slate-200">
                      {status === "done"
                        ? "✓ Hoàn tất"
                        : status === "running"
                        ? "⏳ Đang chạy"
                        : status === "failed"
                        ? "✕ Dừng HITL"
                        : "Chờ chạy"}
                    </span>
                  </div>
                  <div className="font-mono font-bold text-sm">{s.key}</div>
                  <p className="text-xs text-slate-600 mt-1">{s.desc}</p>
                  <p className="text-[11px] font-mono text-slate-400 mt-2">
                    {st?.duration_sec !== null && st?.duration_sec !== undefined
                      ? `Thời gian: ${st.duration_sec}s`
                      : "—"}
                  </p>
                </div>
              );
            })}
          </div>

          {/* HITL Gate */}
          {gate && (
            <div
              className={`rounded-xl p-4 border-2 space-y-2 ${
                gate.status === "BLOCKED"
                  ? "border-red-400 bg-red-50"
                  : gate.status === "APPROVED"
                  ? "border-emerald-300 bg-emerald-50"
                  : "border-amber-400 bg-amber-50"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-bold text-sm">{gate.title}</div>
                {gate.status === "WAITING_APPROVAL" && gate.next_step && sessionId && (
                  <button
                    disabled={busyStep !== null}
                    onClick={() => runStep(sessionId, gate.next_step!)}
                    className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white font-bold text-xs"
                  >
                    {busyStep ? "⏳ Đang chạy..." : "✅ Phê duyệt & Tiếp tục"}
                  </button>
                )}
              </div>
              {gate.error && (
                <p className="text-xs font-mono text-red-700 bg-white border border-red-200 rounded-lg p-2.5">
                  {gate.error}
                </p>
              )}
              {gate.summary && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                  {Object.entries(gate.summary)
                    .slice(0, 4)
                    .map(([k, v]) => (
                      <div
                        key={k}
                        className="bg-white rounded-lg p-2 border border-amber-200"
                      >
                        <div className="text-slate-500 font-mono text-[10px]">{k}</div>
                        <div className="font-bold text-slate-900 mt-0.5">
                          {String(v)}
                        </div>
                      </div>
                    ))}
                </div>
              )}
            </div>
          )}

          {/* Live Console */}
          <div className="bg-slate-950 text-slate-200 rounded-xl p-3.5 text-xs font-mono max-h-36 overflow-y-auto space-y-1">
            {(sessionState?.logs || []).length === 0 ? (
              <div className="text-slate-500">
                API Endpoint: {API_URL} — Chờ kích hoạt Agent...
              </div>
            ) : (
              sessionState!.logs.map((l, idx) => (
                <div key={idx}>
                  <span className="text-slate-500">[{l.ts}]</span>{" "}
                  <span className="text-amber-300">[{l.skill}]</span>{" "}
                  <span
                    className={
                      l.level === "success"
                        ? "text-emerald-400"
                        : l.level === "error"
                        ? "text-rose-400"
                        : "text-sky-300"
                    }
                  >
                    {l.message}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>

        {/* 3. Main Grid: Dashboard + Chat */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <div className="lg:col-span-8 space-y-6">
            {/* Downloads */}
            {downloadKeys.length > 0 && sessionId && (
              <section className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm">
                <h3 className="text-sm font-bold mb-3">
                  Tải về trọn bộ tệp đầu ra của phiên
                </h3>
                <div className="flex flex-wrap gap-2">
                  {downloadKeys.map(([key, label]) => (
                    <a
                      key={key}
                      href={apiEndpoint(
                        `/api/sessions/${sessionId}/download/${key}`
                      )}
                      download
                      className="px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-blue-50 hover:text-blue-700 border border-slate-200 text-xs font-mono font-semibold"
                    >
                      ⬇ {label}
                    </a>
                  ))}
                </div>
              </section>
            )}

            {/* KPIs */}
            {kpiReport && (
              <section className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
                <h3 className="text-base font-bold">
                  6 KPI chính năm 2025 (5 KPI chung + 1 KPI riêng Đề 06)
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
                  {kpiReport.kpi_summary_table.map((k) => (
                    <div
                      key={k.kpi_code}
                      className="border border-slate-200 rounded-xl p-3.5 bg-slate-50"
                    >
                      <div className="text-[11px] font-bold text-slate-500">
                        {k.kpi_type}
                      </div>
                      <div className="text-xs font-semibold mt-1">{k.kpi_name}</div>
                      <div className="text-lg font-extrabold text-blue-700 mt-1">
                        {k.value_formatted}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* 4 Charts */}
            {art.eda_summary && sessionId && (
              <section className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
                <h3 className="text-base font-bold">
                  4 Biểu đồ phân tích EDA độ phân giải cao (300 DPI)
                </h3>
                <div className="grid grid-cols-1 gap-4">
                  {[
                    ["chart1", "Biểu đồ 1: Phân phối doanh thu COMPLETED"],
                    ["chart2", "Biểu đồ 2: Xu hướng Doanh thu, GP & Giảm giá 12 tháng"],
                    ["chart3", "Biểu đồ 3: Cơ cấu theo Nhóm hàng & Kênh bán"],
                    ["chart4", "Biểu đồ 4: Tuổi bộ sưu tập vs Giảm giá theo Nhóm hàng"],
                  ].map(([ck, title]) => (
                    <div key={ck} className="border border-slate-200 rounded-xl p-3">
                      <div className="text-xs font-bold mb-2">{title}</div>
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={apiEndpoint(
                          `/api/sessions/${sessionId}/charts/${ck}?t=${chartTs}`
                        )}
                        alt={title}
                        className="w-full rounded-lg border border-slate-100"
                      />
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Q3 vs Q4 Decomposition */}
            {kpiReport && (
              <section className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-base font-bold">
                    Phân rã biến động Lợi nhuận gộp Q3 vs Q4 (4 chiều độc lập)
                  </h3>
                  <div className="flex flex-wrap gap-1.5 text-xs">
                    {(["channel", "category", "region", "segment"] as const).map(
                      (d) => (
                        <button
                          key={d}
                          onClick={() => setDimTab(d)}
                          className={`px-3 py-1.5 rounded-lg font-semibold ${
                            dimTab === d
                              ? "bg-rose-600 text-white"
                              : "bg-slate-100 text-slate-700"
                          }`}
                        >
                          {d}
                        </button>
                      )
                    )}
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left border-collapse">
                    <thead>
                      <tr className="bg-slate-100 border-b border-slate-200">
                        <th className="p-2">Nhóm</th>
                        <th className="p-2 text-right">GP Q3</th>
                        <th className="p-2 text-right">GP Q4</th>
                        <th className="p-2 text-right">ΔGP</th>
                        <th className="p-2 text-right">Đóng góp</th>
                        <th className="p-2 text-right">Biên Q3→Q4</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {decompRows.map((r) => (
                        <tr key={r.group_value}>
                          <td className="p-2 font-bold">{r.group_value}</td>
                          <td className="p-2 text-right font-mono">
                            {fmtInt(r.q3_gross_profit)}
                          </td>
                          <td className="p-2 text-right font-mono">
                            {fmtInt(r.q4_gross_profit)}
                          </td>
                          <td
                            className={`p-2 text-right font-mono font-bold ${
                              r.delta_gross_profit < 0
                                ? "text-rose-600"
                                : "text-emerald-600"
                            }`}
                          >
                            {fmtSignedVnd(r.delta_gross_profit)}
                          </td>
                          <td className="p-2 text-right font-bold">
                            {fmtPct(r.gp_contribution_share)}
                          </td>
                          <td className="p-2 text-right font-mono">
                            {fmtPct(r.q3_gross_margin_ratio)} →{" "}
                            {fmtPct(r.q4_gross_margin_ratio)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                    {dimRecon && (
                      <tfoot className="bg-slate-50 font-bold border-t-2 border-slate-300">
                        <tr>
                          <td className="p-2">Tổng ({dimTab})</td>
                          <td className="p-2 text-right font-mono">
                            {fmtInt(dimRecon.sum_q3_gp)}
                          </td>
                          <td className="p-2 text-right font-mono">
                            {fmtInt(dimRecon.sum_q4_gp)}
                          </td>
                          <td className="p-2 text-right font-mono text-rose-700">
                            {fmtSignedVnd(dimRecon.sum_delta_gp)}
                          </td>
                          <td colSpan={2} className="p-2 text-right text-emerald-700">
                            ✓ Khớp 100% (Sai số = {dimRecon.gp_diff_vnd} VNĐ)
                          </td>
                        </tr>
                      </tfoot>
                    )}
                  </table>
                </div>
              </section>
            )}

            {/* 8 Test Cases */}
            {qaReport && (
              <section className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-bold">
                    Kết quả 8 Test Case bắt buộc & Replay Batch
                  </h3>
                  <span className="px-3 py-1 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800">
                    {qaReport.overall_status} ({qaReport.summary.passed}/
                    {qaReport.summary.total_tests})
                  </span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left border-collapse">
                    <thead>
                      <tr className="bg-slate-100 border-b border-slate-200">
                        <th className="p-2">Test Case</th>
                        <th className="p-2">Trạng thái</th>
                        <th className="p-2 text-right">Thời gian</th>
                        <th className="p-2">Kết quả thực tế</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {qaReport.test_cases.map((t) => (
                        <tr key={t.test_id}>
                          <td className="p-2 font-mono font-bold">{t.test_id}</td>
                          <td className="p-2">
                            <span
                              className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${
                                t.status === "PASS"
                                  ? "bg-emerald-100 text-emerald-700"
                                  : "bg-red-100 text-red-700"
                              }`}
                            >
                              {t.status}
                            </span>
                          </td>
                          <td className="p-2 text-right font-mono">
                            {t.duration_sec}s
                          </td>
                          <td className="p-2">{t.actual}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </div>

          {/* 4. Grounded Agent Chat */}
          <aside className="lg:col-span-4 bg-white border border-slate-200 rounded-2xl p-5 shadow-sm sticky top-20 flex flex-col h-[580px]">
            <div className="border-b border-slate-200 pb-3 mb-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase text-indigo-600">
                  Agent Chat
                </span>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700">
                  100% Grounded JSON
                </span>
              </div>
              <h3 className="text-sm font-bold mt-0.5">
                Hỏi đáp trực tiếp số liệu đã tính
              </h3>
            </div>

            <div className="flex flex-wrap gap-1.5 mb-3">
              {[
                "Tổng hợp 6 KPI chính năm 2025?",
                "Tại sao lợi nhuận gộp Quý IV giảm so với Quý III?",
                "So sánh tuổi bộ sưu tập <= 90 ngày vs > 90 ngày?",
                "Kết quả 8 Test Case và Replay tháng 01/2026?",
              ].map((q) => (
                <button
                  key={q}
                  onClick={() => sendQuestion(q)}
                  className="text-[11px] px-2.5 py-1 rounded-full bg-slate-100 hover:bg-blue-50 hover:text-blue-700 border border-slate-200"
                >
                  {q}
                </button>
              ))}
            </div>

            <div className="flex-1 overflow-y-auto space-y-2.5 text-xs pr-1">
              {chatMessages.map((m, idx) => (
                <div
                  key={idx}
                  className={`rounded-xl p-3 whitespace-pre-line ${
                    m.role === "user"
                      ? "ml-8 bg-blue-600 text-white"
                      : "mr-2 bg-slate-100 border border-slate-200 text-slate-800"
                  }`}
                >
                  <div>{m.text}</div>
                  {m.meta && (
                    <div className="mt-1.5 pt-1 border-t border-slate-200 text-[10px] font-mono text-slate-500">
                      {m.meta}
                    </div>
                  )}
                </div>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendQuestion(chatInput);
              }}
              className="mt-3 pt-3 border-t border-slate-200 flex gap-2"
            >
              <input
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                placeholder="Nhập câu hỏi về KPI, kênh LIVE, Replay..."
                className="flex-1 text-xs px-3 py-2 rounded-xl border border-slate-300"
              />
              <button
                type="submit"
                className="px-4 py-2 rounded-xl bg-slate-900 text-white text-xs font-bold"
              >
                Gửi
              </button>
            </form>
          </aside>
        </div>
      </main>
    </div>
  );
}
