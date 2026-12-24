"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, ShieldCheck } from "lucide-react";
import { formatINR, formatShortDate } from "@/lib/format";

export interface ActionItem {
  id: string;
  signal_code: string;
  slot: string;
  confidence: string;
  confidence_reason: string;
  headline: string;
  what_happened: string;
  hypothesis: string;
  first_check: string;
  suggested_experiment: string;
  impact_summary: string | null;
  impact_min_inr: number | null;
  impact_max_inr: number | null;
  measurement_plan: string;
  review_date: string | null;
  evidence: Record<string, unknown>;
  narrator_mode: string;
  status: string;
  owner_notes: string | null;
}

interface PrimaryActionCardProps {
  action: ActionItem;
  periodLabel: string;
  onStatusChange: (actionId: string, status: string, notes?: string) => Promise<void>;
}

export function PrimaryActionCard({ action, periodLabel, onStatusChange }: PrimaryActionCardProps) {
  const [showEvidence, setShowEvidence] = useState(false);
  const [saving, setSaving] = useState(false);
  const [noteText, setNoteText] = useState(action.owner_notes || "");

  async function handleAction(status: string) {
    setSaving(true);
    try {
      await onStatusChange(action.id, status, noteText || undefined);
    } finally {
      setSaving(false);
    }
  }

  const isVerified = action.confidence === "Verified";
  const badgeStyle = isVerified
    ? "bg-[#E6F4F1] text-[#00685D] border-[#B7DFD8]"
    : "bg-[#FEF7E6] text-[#854700] border-[#F3D8A0]";

  const scenarios = Array.isArray(action.evidence?.scenarios)
    ? (action.evidence.scenarios as Array<{ label: string; delta_inr: number }>)
    : [];

  return (
    <section className="rounded-xl border border-[#DCE5EA] bg-white p-5 shadow-xs">
      {/* Receipt-like header line */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#EAF0F3] pb-3">
        <span className="text-xs font-medium text-[#4B606B]">{periodLabel}</span>
        <span
          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${badgeStyle}`}
        >
          {isVerified ? <ShieldCheck className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
          {action.confidence}
        </span>
      </div>

      {/* 60-second reading order */}
      <h1 className="mt-3.5 text-lg font-semibold leading-snug text-[#172C35] sm:text-xl">
        {action.headline}
      </h1>

      <p className="mt-2.5 text-sm leading-relaxed text-[#172C35]">{action.what_happened}</p>

      {/* Explicit uncertainty / hypothesis callout */}
      <div className="mt-3 rounded-lg bg-[#FEF7E6] px-3.5 py-2.5 text-xs leading-relaxed text-[#854700]">
        <span className="font-semibold">Possible cause (hypothesis): </span>
        {action.hypothesis}
      </div>

      <div className="mt-3.5 space-y-2 text-sm leading-relaxed text-[#172C35]">
        <p>
          <span className="font-semibold text-[#172C35]">First check: </span>
          {action.first_check}
        </p>
        <p>
          <span className="font-semibold text-[#172C35]">Suggested test: </span>
          {action.suggested_experiment}
        </p>
        {action.impact_summary && (
          <p className="rounded-lg bg-[#EAF3FA] px-3.5 py-2.5 text-sm text-[#172C35]">
            <span className="font-semibold">Possible upside: </span>
            {action.impact_summary}
          </p>
        )}
        <p className="text-xs text-[#4B606B]">
          <span className="font-semibold text-[#172C35]">
            Review on {formatShortDate(action.review_date)}:{" "}
          </span>
          {action.measurement_plan}
        </p>
      </div>

      {/* Primary thumb-friendly actions */}
      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-[#EAF0F3] pt-4">
        <button
          type="button"
          disabled={saving}
          onClick={() => handleAction("started")}
          className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-semibold transition-colors duration-150 ${
            action.status === "started"
              ? "bg-[#E6F4F1] text-[#00685D] ring-1 ring-[#00685D]"
              : "bg-[#00685D] text-white hover:bg-[#005249]"
          }`}
        >
          <CheckCircle2 className="h-4 w-4" />
          {action.status === "started" ? "Test active" : "Start test"}
        </button>

        <button
          type="button"
          onClick={() => setShowEvidence((v) => !v)}
          className="inline-flex items-center gap-1 rounded-lg border border-[#DCE5EA] bg-white px-3 py-2 text-sm font-medium text-[#172C35] transition-colors hover:bg-[#F7F9FA]"
        >
          {showEvidence ? "Hide evidence" : "View evidence"}
          {showEvidence ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>

        <button
          type="button"
          disabled={saving}
          onClick={() => handleAction("tried")}
          className="rounded-lg px-3 py-2 text-sm font-medium text-[#4B606B] transition-colors hover:bg-[#F7F9FA] hover:text-[#172C35]"
        >
          Already tried
        </button>

        <button
          type="button"
          disabled={saving}
          onClick={() => handleAction("declined")}
          className="rounded-lg px-3 py-2 text-sm font-medium text-[#4B606B] transition-colors hover:bg-[#F7F9FA] hover:text-[#172C35]"
        >
          Not relevant
        </button>
      </div>

      {/* Collapsible evidence & sensitivity drawer (preserves scroll position) */}
      {showEvidence && (
        <div className="mt-4 rounded-lg border border-[#DCE5EA] bg-[#F7F9FA] p-4 text-xs text-[#172C35] space-y-3">
          <div>
            <p className="font-semibold text-[#172C35]">Confidence basis</p>
            <p className="mt-0.5 text-[#4B606B]">{action.confidence_reason}</p>
          </div>

          {scenarios.length > 0 && (
            <div>
              <p className="font-semibold text-[#172C35] mb-1.5">Scenario check (explicit assumptions)</p>
              <div className="overflow-x-auto rounded border border-[#DCE5EA] bg-white">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#EAF3FA] text-[#172C35]">
                    <tr>
                      <th className="px-3 py-1.5 font-medium">Scenario</th>
                      <th className="px-3 py-1.5 text-right font-medium">Est. contribution change</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAF0F3]">
                    {scenarios.map((sc, i) => (
                      <tr key={i}>
                        <td className="px-3 py-1.5 text-[#4B606B]">{sc.label}</td>
                        <td className="px-3 py-1.5 text-right font-medium tabular-nums">
                          {formatINR(sc.delta_inr, true)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div>
            <label className="block font-semibold text-[#172C35] mb-1">
              Owner note (optional — logged with your test status)
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={noteText}
                onChange={(e) => setNoteText(e.target.value)}
                placeholder="e.g., Checked stock — ran out Tuesday 5 PM"
                className="flex-1 rounded-lg border border-[#DCE5EA] bg-white px-3 py-1.5 text-xs text-[#172C35]"
              />
              <button
                type="button"
                disabled={saving}
                onClick={() => handleAction(action.status === "pending" ? "started" : action.status)}
                className="rounded-lg bg-[#172C35] px-3 py-1.5 text-xs font-medium text-white hover:opacity-90"
              >
                Save note
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
