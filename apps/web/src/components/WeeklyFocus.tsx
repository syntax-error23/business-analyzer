"use client";
import { useState } from "react";
import { ArrowRight, Check, CalendarDays } from "lucide-react";
import { formatINR, formatShortDate } from "@/lib/format";
import { Dialog } from "./AppShell";
import { Storefront } from "./Storefront";
export interface ActionItem {
  id: string;
  headline: string;
  status: string;
  what_happened: string;
  hypothesis: string;
  confidence: string;
  confidence_reason: string;
  first_check: string;
  suggested_experiment: string;
  measurement_plan: string;
  impact_summary: string | null;
  review_date: string | null;
  owner_notes: string | null;
  evidence: { scenarios?: { label: string; delta_inr: number }[] };
}
type Props = {
  action: ActionItem;
  onUpdate: (id: string, status: string, note: string) => Promise<void>;
};
const statuses: Record<string, string> = {
  pending: "Suggested",
  started: "In progress",
  tried: "Tried",
  declined: "Declined",
  inconclusive: "Inconclusive",
  keep: "Kept",
  not_relevant: "Not relevant",
};
export function ActionDetails({ action: a, onUpdate, onClose }: Props & { onClose: () => void }) {
  const [note, setNote] = useState(a.owner_notes ?? ""),
    [status, setStatus] = useState(a.status);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function save(next: string) {
    setBusy(true);
    try {
      await onUpdate(a.id, next, note);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Update failed");
      setBusy(false);
    }
  }
  return (
    <Dialog title="Action plan" onClose={onClose}>
      <div className="plan">
        <h2>{a.headline}</h2>
        <p>{a.what_happened}</p>
        <details>
          <summary>{a.confidence} evidence</summary>
          <p>{a.confidence_reason}</p>
          {a.evidence?.scenarios?.map((s) => (
            <div className="scenario" key={s.label}>
              <span>{s.label}</span>
              <b>{formatINR(s.delta_inr, true)}</b>
            </div>
          ))}
        </details>
        {[
          ["Possible explanation", a.hypothesis],
          ["Check first", a.first_check],
          ["What to try", a.suggested_experiment],
          ["Potential impact", a.impact_summary],
          ["How to measure it", a.measurement_plan],
        ].map(
          ([label, value]) =>
            value && (
              <div key={label}>
                <h3>{label}</h3>
                <p>{value}</p>
              </div>
            ),
        )}
        {a.review_date && (
          <strong className="row">
            <CalendarDays size={16} />
            Review on {formatShortDate(a.review_date)}
          </strong>
        )}
        <label>
          Notes
          <textarea
            placeholder="What did you try?"
            maxLength={600}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </label>
        <label>
          Status
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            {Object.entries(statuses).map(([key, v]) => (
              <option key={key} value={key}>
                {v}
              </option>
            ))}
          </select>
        </label>
        {error && <p role="alert">{error}</p>}
        <div className="row">
          <button
            className="button"
            disabled={busy}
            onClick={() => save(status === "pending" && a.status === "pending" ? "started" : status)}
          >
            <Check size={17} />
            {busy
              ? "Saving…"
              : status === "pending" && a.status === "pending"
                ? "Start test"
                : "Save changes"}
          </button>
          {a.status === "pending" && status === "pending" && (
            <button className="button light" disabled={busy} onClick={() => save("declined")}>
              Decline
            </button>
          )}
        </div>
      </div>
    </Dialog>
  );
}
export function Focus({
  action,
  onOpen,
  date,
  report,
}: {
  action: ActionItem | null;
  onOpen: () => void;
  date: React.ReactNode;
  report: React.ReactNode;
}) {
  return (
    <section className="weekly-focus">
      <div className="story">
        <div className="row dateline">
          <strong>Weekly brief</strong>
          {date}
        </div>
        <h1>{action?.headline ?? "Keep an eye on this week’s results"}</h1>
        <p>
          {action?.what_happened ??
            "No new action stood out in this week’s figures. Review your sales and check any tests in progress."}
        </p>
        <div className="row tools">
          {action && (
            <button className="button" onClick={onOpen}>
              {action.status === "pending" ? "View action plan" : "Review action"}
              <ArrowRight size={17} />
            </button>
          )}
          {report}
          {action && action.status !== "pending" && <small>{statuses[action.status]}</small>}
        </div>
      </div>
      <Storefront />
    </section>
  );
}
