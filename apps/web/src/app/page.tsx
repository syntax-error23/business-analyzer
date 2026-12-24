"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Download,
  RefreshCw,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppShell } from "@/components/AppShell";
import { ActionItem, PrimaryActionCard } from "@/components/PrimaryActionCard";
import { ApiError, apiFetch, getApiUrl } from "@/lib/api";
import { formatINR, formatShortDate } from "@/lib/format";

interface BriefResponse {
  has_data: boolean;
  outlet: { id: string; name: string; tax_basis: string; ai_processing_consented: boolean };
  last_upload: { filename: string; status: string; uploaded_at: string; date_max: string | null } | null;
  snapshot: {
    id: string;
    version_number: number;
    period_start: string;
    period_end: string;
    compare_start: string | null;
    compare_end: string | null;
    data_tier: string;
    completeness: {
      trading_days: number;
      cost_coverage_pct: number;
      costed_items_count: number;
      total_active_items_count: number;
      feedback_count: number;
    };
    reconciliation: {
      overall_status: string;
      summary: string;
      days_reconciled: number;
      days_with_variance: number;
    };
    waterfall: {
      current: {
        net_sales_inr: number;
        realised_revenue_inr: number;
        fulfilled_bills: number | null;
        aov_inr: number | null;
        covered_direct_contribution_inr: number;
        cost_coverage_pct: number;
        discounts_inr: number;
        commissions_inr: number;
      };
      prior: {
        net_sales_inr: number;
        fulfilled_bills: number | null;
        aov_inr: number | null;
      };
    };
    comparison: {
      net_sales_delta_inr: number;
      net_sales_delta_pct: number | null;
      volume_effect_inr: number | null;
      aov_effect_inr: number | null;
    };
    daily_series: Array<{ date: string; weekday: string; net_sales_inr: number; note: string }>;
  } | null;
  previous_action: ActionItem | null;
  primary_action: ActionItem | null;
  observations: ActionItem[];
  action_history: ActionItem[];
  report: {
    id: string;
    reminder_text: string;
    opt_in_summary_text: string;
    has_pdf: boolean;
  } | null;
}

export default function ThisWeekPage() {
  const router = useRouter();
  const [data, setData] = useState<BriefResponse | null>(null);
  const [userEmail, setUserEmail] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [showChart, setShowChart] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [copiedMode, setCopiedMode] = useState<"reminder" | "summary" | null>(null);
  const [recomputing, setRecomputing] = useState(false);

  async function loadBrief() {
    try {
      const [me, brief] = await Promise.all([
        apiFetch<{ email: string }>("/api/auth/me"),
        apiFetch<BriefResponse>("/api/diagnosis/this-week"),
      ]);
      setUserEmail(me.email);
      setData(brief);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadBrief();
  }, []);

  async function handleActionUpdate(actionId: string, status: string, ownerNotes?: string) {
    await apiFetch(`/api/diagnosis/actions/${actionId}`, {
      method: "PATCH",
      body: JSON.stringify({ status, owner_notes: ownerNotes }),
    });
    await loadBrief();
  }

  async function handleRecompute() {
    setRecomputing(true);
    try {
      await apiFetch("/api/diagnosis/recompute", { method: "POST" });
      await loadBrief();
    } finally {
      setRecomputing(false);
    }
  }

  async function copyText(mode: "reminder" | "summary") {
    if (!data?.report) return;
    const text = mode === "reminder" ? data.report.reminder_text : data.report.opt_in_summary_text;
    await navigator.clipboard.writeText(text);
    setCopiedMode(mode);
    setTimeout(() => setCopiedMode(null), 2200);
  }

  if (loading) {
    return (
      <AppShell>
        <div className="space-y-4">
          <div className="h-44 animate-pulse rounded-xl bg-white border border-[#DCE5EA]" />
          <div className="h-24 animate-pulse rounded-xl bg-white border border-[#DCE5EA]" />
        </div>
      </AppShell>
    );
  }

  if (!data || !data.has_data || !data.snapshot) {
    return (
      <AppShell outletName={data?.outlet.name} userEmail={userEmail}>
        <div className="rounded-xl border border-[#DCE5EA] bg-white p-6 text-center">
          <h1 className="text-lg font-semibold text-[#172C35]">No sales data uploaded yet</h1>
          <p className="mt-2 text-sm text-[#4B606B]">
            Upload your POS CSV/Excel export or download the 5-sheet Kompally pilot workbook to generate
            your first reconciled weekly brief.
          </p>
          <Link
            href="/uploads"
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-[#00685D] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#005249]"
          >
            <Upload className="h-4 w-4" />
            Go to Uploads
          </Link>
        </div>
      </AppShell>
    );
  }

  const snap = data.snapshot;
  const wf = snap.waterfall.current;
  const comp = snap.comparison;
  const recon = snap.reconciliation;
  const periodLabel = `This week · ${formatShortDate(snap.period_start)}–${formatShortDate(snap.period_end)}`;

  return (
    <AppShell outletName={data.outlet.name} userEmail={userEmail}>
      <div className="space-y-4">
        {/* Top status & export strip */}
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#DCE5EA] bg-white px-4 py-2.5 text-xs">
          <div className="flex flex-wrap items-center gap-2 text-[#4B606B]">
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-medium ${
                recon.overall_status === "verified"
                  ? "bg-[#E6F4F1] text-[#00685D]"
                  : "bg-[#FEF7E6] text-[#854700]"
              }`}
            >
              {recon.overall_status === "verified" ? (
                <ShieldCheck className="h-3.5 w-3.5" />
              ) : (
                <AlertCircle className="h-3.5 w-3.5" />
              )}
              {recon.overall_status === "verified" ? "Totals reconciled" : "Check close totals"}
            </span>
            <span>
              Tier: <strong className="text-[#172C35]">{snap.data_tier.toUpperCase()}</strong>
            </span>
            <span>
              Costs: <strong className="text-[#172C35]">{snap.completeness.cost_coverage_pct}%</strong> of sales
            </span>
            {data.last_upload?.date_max && (
              <span>Data through {formatShortDate(data.last_upload.date_max)}</span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {data.report?.has_pdf && (
              <a
                href={getApiUrl("/api/reports/latest/pdf")}
                className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5EA] bg-white px-2.5 py-1.5 font-medium text-[#172C35] hover:bg-[#F7F9FA]"
              >
                <Download className="h-3.5 w-3.5" />
                PDF brief
              </a>
            )}
            {data.report && (
              <button
                type="button"
                onClick={() => copyText("reminder")}
                className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5EA] bg-white px-2.5 py-1.5 font-medium text-[#172C35] hover:bg-[#F7F9FA]"
                title="Privacy-safe reminder link without ₹ figures on lock screens"
              >
                {copiedMode === "reminder" ? <Check className="h-3.5 w-3.5 text-[#00685D]" /> : <Copy className="h-3.5 w-3.5" />}
                {copiedMode === "reminder" ? "Copied link" : "Private reminder"}
              </button>
            )}
            {data.report && (
              <button
                type="button"
                onClick={() => copyText("summary")}
                className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5EA] bg-white px-2.5 py-1.5 font-medium text-[#4B606B] hover:bg-[#F7F9FA]"
                title="Opt-in plain text summary containing ₹ totals"
              >
                {copiedMode === "summary" ? <Check className="h-3.5 w-3.5 text-[#00685D]" /> : <Copy className="h-3.5 w-3.5" />}
                {copiedMode === "summary" ? "Copied text" : "Copy text"}
              </button>
            )}
            <button
              type="button"
              onClick={handleRecompute}
              disabled={recomputing}
              className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5EA] px-2 py-1.5 text-[#4B606B] hover:bg-[#F7F9FA]"
              title="Refresh weekly brief"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${recomputing ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>

        {/* Previous action result placed ABOVE new suggestion when due */}
        {data.previous_action && (
          <div className="rounded-xl border border-[#DCE5EA] bg-[#EAF3FA] px-4 py-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="text-xs font-semibold uppercase tracking-wide text-[#4B606B]">
                  Previous test check-in · {data.previous_action.status.replace("_", " ")}
                </span>
                <p className="font-medium text-[#172C35]">{data.previous_action.headline}</p>
                {data.previous_action.owner_notes && (
                  <p className="mt-0.5 text-xs text-[#4B606B]">Note: {data.previous_action.owner_notes}</p>
                )}
              </div>
              <div className="flex gap-1.5 text-xs">
                <button
                  type="button"
                  onClick={() => handleActionUpdate(data.previous_action!.id, "keep")}
                  className="rounded-lg bg-white px-2.5 py-1 font-medium text-[#00685D] border border-[#B7DFD8]"
                >
                  Keep change
                </button>
                <button
                  type="button"
                  onClick={() => handleActionUpdate(data.previous_action!.id, "inconclusive")}
                  className="rounded-lg bg-white px-2.5 py-1 font-medium text-[#4B606B] border border-[#DCE5EA]"
                >
                  Inconclusive
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Primary weekly decision card (60-second reading order) */}
        {data.primary_action ? (
          <PrimaryActionCard
            action={data.primary_action}
            periodLabel={periodLabel}
            onStatusChange={handleActionUpdate}
          />
        ) : (
          <section className="rounded-xl border border-[#DCE5EA] bg-white p-5">
            <p className="text-xs text-[#4B606B]">{periodLabel}</p>
            <h1 className="mt-2 text-lg font-semibold text-[#172C35]">Continue your current test</h1>
            <p className="mt-1 text-sm text-[#4B606B]">
              No material new profit leak or sales shift crossed thresholds this week. Keep monitoring your
              active test until its scheduled review date.
            </p>
          </section>
        )}

        {/* Compact vital strip with matched comparison dates & Volume/AOV bridge */}
        <section className="rounded-xl border border-[#DCE5EA] bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 text-xs text-[#4B606B]">
            <span>
              Matched week: <strong className="text-[#172C35]">{formatShortDate(snap.period_start)}–{formatShortDate(snap.period_end)}</strong>{" "}
              vs {formatShortDate(snap.compare_start)}–{formatShortDate(snap.compare_end)}
            </span>
            {comp.net_sales_delta_pct !== null && (
              <span className="font-medium tabular-nums text-[#172C35]">
                {formatINR(comp.net_sales_delta_inr, true)} ({comp.net_sales_delta_pct > 0 ? "+" : ""}
                {comp.net_sales_delta_pct}%)
              </span>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-lg bg-[#F7F9FA] p-3">
              <p className="text-xs text-[#4B606B]">Net sales (ex-GST)</p>
              <p className="mt-1 text-right text-lg font-semibold tabular-nums text-[#172C35]">
                {formatINR(wf.net_sales_inr)}
              </p>
            </div>
            <div className="rounded-lg bg-[#F7F9FA] p-3">
              <p className="text-xs text-[#4B606B]">Realised revenue</p>
              <p className="mt-1 text-right text-lg font-semibold tabular-nums text-[#172C35]">
                {formatINR(wf.realised_revenue_inr)}
              </p>
            </div>
            <div className="rounded-lg bg-[#F7F9FA] p-3">
              <p className="text-xs text-[#4B606B]">Fulfilled bills / AOV</p>
              <p className="mt-1 text-right text-lg font-semibold tabular-nums text-[#172C35]">
                {wf.fulfilled_bills !== null ? `${wf.fulfilled_bills} · ${formatINR(wf.aov_inr)}` : "Unavailable"}
              </p>
            </div>
            <div className="rounded-lg bg-[#EAF3FA] p-3">
              <p className="text-xs text-[#4B606B]">
                Covered contribution ({wf.cost_coverage_pct}%)
              </p>
              <p className="mt-1 text-right text-lg font-semibold tabular-nums text-[#172C35]">
                {wf.cost_coverage_pct > 0 ? formatINR(wf.covered_direct_contribution_inr) : "Add costs"}
              </p>
            </div>
          </div>

          {comp.volume_effect_inr !== null && comp.aov_effect_inr !== null && (
            <p className="mt-3 text-xs text-[#4B606B]">
              <strong className="text-[#172C35]">Change breakdown:</strong> Bill volume contributed{" "}
              <span className="font-medium tabular-nums text-[#172C35]">
                {formatINR(comp.volume_effect_inr, true)}
              </span>
              , while average bill value contributed{" "}
              <span className="font-medium tabular-nums text-[#172C35]">
                {formatINR(comp.aov_effect_inr, true)}
              </span>
              .
            </p>
          )}
        </section>

        {/* Up to two supporting observations */}
        {data.observations.length > 0 && (
          <section className="space-y-2.5">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-[#4B606B]">
              Supporting observations ({data.observations.length})
            </h2>
            {data.observations.map((obs) => (
              <div
                key={obs.id}
                className="rounded-xl border border-[#DCE5EA] bg-white p-4 text-sm"
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="font-semibold text-[#172C35]">{obs.headline}</p>
                  <span className="shrink-0 rounded-full bg-[#FEF7E6] px-2 py-0.5 text-xs font-medium text-[#854700]">
                    {obs.confidence}
                  </span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-[#4B606B]">{obs.what_happened}</p>
                {obs.impact_summary && (
                  <p className="mt-1.5 text-xs font-medium text-[#00685D]">{obs.impact_summary}</p>
                )}
              </div>
            ))}
          </section>
        )}

        {/* Single supporting chart loaded on demand */}
        <section className="rounded-xl border border-[#DCE5EA] bg-white">
          <button
            type="button"
            onClick={() => setShowChart((v) => !v)}
            className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-medium text-[#172C35]"
          >
            <span>Daily net sales trend (last 28 days)</span>
            {showChart ? <ChevronUp className="h-4 w-4 text-[#4B606B]" /> : <ChevronDown className="h-4 w-4 text-[#4B606B]" />}
          </button>
          {showChart && (
            <div className="border-t border-[#EAF0F3] px-4 py-4">
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={snap.daily_series}>
                    <XAxis dataKey="date" tickFormatter={(v) => formatShortDate(v)} tick={{ fontSize: 11, fill: "#4B606B" }} />
                    <YAxis tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} tick={{ fontSize: 11, fill: "#4B606B" }} width={46} />
                    <Tooltip
                      formatter={(val: number) => [formatINR(val), "Net sales"]}
                      labelFormatter={(lbl) => formatShortDate(String(lbl))}
                    />
                    <Bar dataKey="net_sales_inr" fill="#00685D" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </section>

        {/* Action history inside weekly view */}
        {data.action_history.length > 0 && (
          <section className="rounded-xl border border-[#DCE5EA] bg-white">
            <button
              type="button"
              onClick={() => setShowHistory((v) => !v)}
              className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-medium text-[#172C35]"
            >
              <span>Action history ({data.action_history.length})</span>
              {showHistory ? <ChevronUp className="h-4 w-4 text-[#4B606B]" /> : <ChevronDown className="h-4 w-4 text-[#4B606B]" />}
            </button>
            {showHistory && (
              <div className="divide-y divide-[#EAF0F3] border-t border-[#EAF0F3]">
                {data.action_history.map((h) => (
                  <div key={h.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs">
                    <div>
                      <p className="font-medium text-[#172C35]">{h.headline}</p>
                      {h.owner_notes && <p className="text-[#4B606B]">{h.owner_notes}</p>}
                    </div>
                    <span className="rounded-full bg-[#EAF3FA] px-2.5 py-0.5 font-medium capitalize text-[#172C35]">
                      {h.status.replace("_", " ")}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}
      </div>
    </AppShell>
  );
}
