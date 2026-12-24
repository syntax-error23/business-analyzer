"use client";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  CalendarDays,
  ChevronDown,
  ChevronRight,
  Copy,
  Download,
  RefreshCw,
  ShieldCheck,
  ShieldAlert,
  UploadCloud,
  FileText,
} from "lucide-react";
import { AppShell, LoadError, Popover } from "@/components/AppShell";
import { ActionDetails, ActionItem, Focus } from "@/components/PrimaryActionCard";
import { Trend, Mix, Highlights, Snapshot } from "@/components/WeeklyCharts";
import { ApiError, apiFetch, getApiUrl } from "@/lib/api";
import { formatINR, formatShortDate } from "@/lib/format";

type Brief = {
  outlet: { name: string };
  snapshot: Snapshot | null;
  previous_action: ActionItem | null;
  primary_action: ActionItem | null;
  observations: ActionItem[];
  action_history: ActionItem[];
  report: { has_pdf: boolean; reminder_text: string; opt_in_summary_text: string } | null;
};
export default function Week() {
  const router = useRouter();
  const [data, setData] = useState<Brief | null>(null),
    [email, setEmail] = useState("");
  const [detail, setDetail] = useState<ActionItem | null>(null);
  const [failed, setFailed] = useState(false),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState("");
  const load = useCallback(
    async (signal?: AbortSignal) => {
      setFailed(false);
      try {
        const [me, brief] = await Promise.all([
          apiFetch<{ email: string }>("/api/auth/me", { signal }),
          apiFetch<Brief>("/api/diagnosis/this-week", { signal }),
        ]);
        if (!signal?.aborted) {
          setEmail(me.email);
          setData(brief);
        }
      } catch (e) {
        if (signal?.aborted) return;
        if (e instanceof ApiError && e.status === 401) router.replace("/login");
        else setFailed(true);
      }
    },
    [router],
  );
  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);
  useEffect(() => {
    if (notice) {
      const t = setTimeout(() => setNotice(""), 4000);
      return () => clearTimeout(t);
    }
  }, [notice]);
  async function update(id: string, status: string, note: string) {
    await apiFetch("/api/diagnosis/actions/" + id, {
      method: "PATCH",
      body: JSON.stringify({ status, owner_notes: note }),
    });
    setNotice("Action saved");
    await load();
  }
  async function recompute() {
    setBusy(true);
    try {
      await apiFetch("/api/diagnosis/recompute", { method: "POST" });
      await load();
    } catch {
      setNotice("Couldn’t refresh the brief. Try again.");
    } finally {
      setBusy(false);
    }
  }
  async function copy(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setNotice("Copied to clipboard");
    } catch {
      setNotice("Clipboard unavailable. Check your browser permissions.");
    }
  }
  const snap = data?.snapshot,
    report = data?.report,
    verified = snap?.reconciliation.overall_status === "verified";
  const previous = data?.previous_action;
  return (
    <AppShell outletName={data?.outlet.name} userEmail={email}>
      {notice && (
        <div role="status" className="toast">
          {notice}
        </div>
      )}
      {failed ? (
        <LoadError retry={() => load()} />
      ) : !data ? (
        <div className="skeleton" aria-label="Loading brief" />
      ) : !snap ? (
        <div className="blank">
          <h1>Let’s get your first brief ready</h1>
          <p>Upload your sales export to find out how your café is doing.</p>
          <Link href="/uploads" className="button">
            <UploadCloud size={18} />
            Upload sales
          </Link>
        </div>
      ) : (
        <div className="overview">
          <div className="page-head">
            <h1>Weekly overview</h1>
            <div className="row tools">
              <span className="row date">
                <CalendarDays size={17} />
                {formatShortDate(snap.period_start)} – {formatShortDate(snap.period_end)}{" "}
                {snap.period_end.slice(0, 4)}
              </span>
              <Popover
                label="Report options"
                trigger={
                  <span className="button light">
                    <Download size={16} />
                    Report
                    <ChevronDown size={15} />
                  </span>
                }
              >
                {report?.has_pdf && (
                  <a href={getApiUrl("/api/reports/latest/pdf")}>
                    <FileText size={16} />
                    Download PDF
                  </a>
                )}
                {report && (
                  <>
                    <button onClick={() => copy(report.reminder_text)}>
                      <Copy size={16} />
                      Copy private reminder
                    </button>
                    <button onClick={() => copy(report.opt_in_summary_text)}>
                      <Copy size={16} />
                      Copy financial summary
                    </button>
                  </>
                )}
                <button disabled={busy} onClick={recompute}>
                  <RefreshCw size={16} />
                  {busy ? "Refreshing…" : "Refresh brief"}
                </button>
              </Popover>
            </div>
          </div>
          {previous && ["started", "tried"].includes(previous.status) && (
            <button className="followup" onClick={() => setDetail(previous)}>
              Review previous test · {previous.headline}
              <ChevronRight size={16} />
            </button>
          )}
          <Focus action={data.primary_action} onOpen={() => setDetail(data.primary_action)} />
          <Highlights snap={snap} />
          <div className="chart-grid">
            <Trend days={snap.daily_series} />
            <Mix channels={snap.channels} />
          </div>
          <div className="panel more">
            <div className="row apart">
              <h2>Weekly insights</h2>
              <Link href="/sales-menu" className="row">
                Sales & menu <ChevronRight size={16} />
              </Link>
            </div>
            {data.observations.map((a) => (
              <button key={a.id} onClick={() => setDetail(a)}>
                {a.headline}
                <ChevronRight size={17} />
              </button>
            ))}
            <details>
              <summary>
                {verified ? <ShieldCheck size={19} /> : <ShieldAlert size={19} />}
                {verified ? "Totals reconciled" : "Review close totals"} ·{" "}
                {snap.completeness.cost_coverage_pct}% cost coverage
              </summary>
              <p>
                {snap.reconciliation.summary} Costs are recorded for{" "}
                {snap.completeness.costed_items_count} of {snap.completeness.total_active_items_count}{" "}
                active items in the menu window. Contribution only covers costed items.
              </p>
              {snap.comparison.volume_effect_inr != null && (
                <p>
                  Change from order volume {formatINR(snap.comparison.volume_effect_inr, true)} · Change
                  from average bill {formatINR(snap.comparison.aov_effect_inr, true)}
                </p>
              )}
              <Link href="/uploads">Review uploads</Link>
            </details>
            {data.action_history.length > 0 && (
              <details>
                <summary>Action history ({data.action_history.length})</summary>
                {data.action_history.map((a) => (
                  <button key={a.id} onClick={() => setDetail(a)}>
                    {a.headline}
                    <span>{a.status.replaceAll("_", " ")}</span>
                  </button>
                ))}
              </details>
            )}
          </div>
        </div>
      )}
      {detail && <ActionDetails action={detail} onClose={() => setDetail(null)} onUpdate={update} />}
    </AppShell>
  );
}
