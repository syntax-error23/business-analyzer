"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, ShieldCheck, Trash2, Upload } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { ApiError, apiFetch, getApiUrl } from "@/lib/api";
import { formatINR, formatShortDate } from "@/lib/format";

interface PreviewPayload {
  filename: string;
  already_uploaded: boolean;
  source_type: string;
  sheets_detected: string[];
  headers: string[];
  suggested_mapping: Record<string, string>;
  using_saved_mapping: boolean;
  pii_columns_dropped: string[];
  sample_rows: Array<Record<string, string>>;
  row_count_estimate: number;
  warnings: string[];
  default_tax_basis: string;
}

interface UploadHistoryPayload {
  uploads: Array<{
    id: string;
    filename: string;
    source_type: string;
    status: string;
    date_min: string | null;
    date_max: string | null;
    rows_imported: number;
    rows_skipped_dupe: number;
    rows_errored: number;
    pii_columns_dropped: string[];
    reconciliation: { overall_status?: string; summary?: string };
    created_at: string;
  }>;
  recent_errors: Array<{ sheet_name: string; row_number: number; error_code: string; error_detail: string }>;
}

interface OutletSettings {
  outlet_name: string;
  tax_basis: string;
  business_day_cutoff: string;
  gst_rate_pct: number;
  monthly_fixed_expenses_inr: number | null;
  raw_file_retention_days: number;
  ai_processing_consented: boolean;
  channel_defaults_json: Record<string, { commission_pct: number; default_packaging_paise?: number }>;
}

export default function UploadsPage() {
  const router = useRouter();
  const [userEmail, setUserEmail] = useState("");
  const [settings, setSettings] = useState<OutletSettings | null>(null);
  const [history, setHistory] = useState<UploadHistoryPayload | null>(null);
  const [reconDays, setReconDays] = useState<Array<{
    business_date: string;
    open_status: string;
    control_net_sales_inr: number | null;
    orders_net_sales_inr: number;
    variance_inr: number | null;
    status: string;
  }>>([]);

  // Upload wizard state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<PreviewPayload | null>(null);
  const [taxBasis, setTaxBasis] = useState("exclusive");
  const [saveMappingName, setSaveMappingName] = useState("Primary POS Export");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Settings form state
  const [fixedExp, setFixedExp] = useState("");
  const [swiggyPct, setSwiggyPct] = useState("22");
  const [zomatoPct, setZomatoPct] = useState("23");
  const [retentionDays, setRetentionDays] = useState("7");
  const [aiConsent, setAiConsent] = useState(false);
  const [settingsSaved, setSettingsSaved] = useState(false);

  async function loadAll() {
    try {
      const [me, setRes, histRes, salesRes] = await Promise.all([
        apiFetch<{ email: string }>("/api/auth/me"),
        apiFetch<OutletSettings>("/api/outlet/settings"),
        apiFetch<UploadHistoryPayload>("/api/uploads/history"),
        apiFetch<{ reconciliation: { recent_days?: typeof reconDays } }>("/api/analytics/sales-menu"),
      ]);
      setUserEmail(me.email);
      setSettings(setRes);
      setTaxBasis(setRes.tax_basis);
      setFixedExp(setRes.monthly_fixed_expenses_inr !== null ? String(setRes.monthly_fixed_expenses_inr) : "");
      setSwiggyPct(String(setRes.channel_defaults_json?.swiggy?.commission_pct ?? 22));
      setZomatoPct(String(setRes.channel_defaults_json?.zomato?.commission_pct ?? 23));
      setRetentionDays(String(setRes.raw_file_retention_days));
      setAiConsent(setRes.ai_processing_consented);
      setHistory(histRes);
      setReconDays(salesRes.reconciliation?.recent_days || []);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
      }
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleFilePick(file: File | null) {
    setSelectedFile(file);
    setPreview(null);
    setError(null);
    setMessage(null);
    if (!file) return;

    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiFetch<PreviewPayload>("/api/uploads/preview", {
        method: "POST",
        body: fd,
      });
      setPreview(res);
      setTaxBasis(res.default_tax_basis);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not inspect file");
    } finally {
      setBusy(false);
    }
  }

  async function handleCommit() {
    if (!selectedFile || !preview) return;
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", selectedFile);
      fd.append("column_map_json", JSON.stringify(preview.suggested_mapping));
      fd.append("tax_basis", taxBasis);
      if (saveMappingName.trim()) fd.append("save_mapping_name", saveMappingName.trim());
      const res = await apiFetch<{
        rows_imported: number;
        rows_skipped_dupe: number;
        rows_errored: number;
        reconciliation: { summary?: string };
      }>("/api/uploads/commit", {
        method: "POST",
        body: fd,
      });
      setMessage(
        `Imported ${res.rows_imported} lines (${res.rows_skipped_dupe} duplicates skipped, ${res.rows_errored} errors). ${res.reconciliation?.summary || ""}`
      );
      setSelectedFile(null);
      setPreview(null);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveSettings(e: React.FormEvent) {
    e.preventDefault();
    if (!settings) return;
    const chDefaults = {
      ...(settings.channel_defaults_json || {}),
      swiggy: { ...(settings.channel_defaults_json?.swiggy || {}), commission_pct: Number(swiggyPct || 0) },
      zomato: { ...(settings.channel_defaults_json?.zomato || {}), commission_pct: Number(zomatoPct || 0) },
    };
    await apiFetch("/api/outlet/settings", {
      method: "PATCH",
      body: JSON.stringify({
        tax_basis: taxBasis,
        monthly_fixed_expenses_inr: fixedExp ? Number(fixedExp) : null,
        raw_file_retention_days: Number(retentionDays),
        ai_processing_consented: aiConsent,
        channel_defaults_json: chDefaults,
      }),
    });
    setSettingsSaved(true);
    setTimeout(() => setSettingsSaved(false), 2500);
    await loadAll();
  }

  async function handlePurgeAll() {
    const ok = window.confirm(
      "Permanently delete ALL uploaded sales, costs, feedback, reports, and raw files for this workspace? This cannot be undone."
    );
    if (!ok) return;
    await apiFetch("/api/outlet/data-purge", { method: "DELETE" });
    setMessage("All business data and raw files for this workspace have been deleted.");
    await loadAll();
  }

  return (
    <AppShell outletName={settings?.outlet_name} userEmail={userEmail}>
      <div className="space-y-5">
        {/* Step 1: Upload + Pilot Template */}
        <section className="rounded-xl border border-[#DCE5EA] bg-white p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h1 className="text-lg font-semibold text-[#172C35]">Upload sales, costs & close totals</h1>
              <p className="mt-0.5 text-xs text-[#4B606B]">
                Accepts POS CSV/XLSX exports or the 5-sheet Kompally Pilot Workbook. Customer phone numbers,
                emails and payment IDs are dropped automatically before saving.
              </p>
            </div>
            <a
              href={getApiUrl("/api/uploads/template")}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#DCE5EA] bg-[#EAF3FA] px-3 py-2 text-xs font-semibold text-[#172C35] hover:opacity-90"
            >
              <Download className="h-3.5 w-3.5" />
              Download 5-sheet workbook
            </a>
          </div>

          <label className="mt-4 flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-[#CBD5E1] bg-[#F7F9FA] px-4 py-6 text-center transition-colors hover:border-[#00685D]">
            <FileSpreadsheet className="h-7 w-7 text-[#00685D]" />
            <span className="mt-2 text-sm font-medium text-[#172C35]">
              {selectedFile ? selectedFile.name : "Choose CSV or XLSX export to preview"}
            </span>
            <span className="mt-0.5 text-xs text-[#4B606B]">
              Macros & external links are blocked · Duplicate overlapping dates are skipped safely
            </span>
            <input
              type="file"
              accept=".csv,.xlsx"
              className="hidden"
              onChange={(e) => handleFilePick(e.target.files?.[0] || null)}
            />
          </label>

          {busy && <p className="mt-3 text-xs text-[#4B606B]">Checking file structure and PII columns...</p>}
          {error && <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{error}</p>}
          {message && (
            <p className="mt-3 flex items-center gap-1.5 rounded-lg bg-[#E6F4F1] px-3 py-2 text-xs font-medium text-[#00685D]">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              {message}
            </p>
          )}

          {/* Step 2: Interactive Preview & Confirmation */}
          {preview && (
            <div className="mt-4 space-y-3 rounded-xl border border-[#DCE5EA] bg-[#F7F9FA] p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-[#172C35]">
                  Preview: {preview.filename} ({preview.row_count_estimate} rows · {preview.source_type})
                </span>
                <span className="text-[#4B606B]">Sheets: {preview.sheets_detected.join(", ")}</span>
              </div>

              {preview.warnings.length > 0 && (
                <div className="space-y-1 rounded-lg bg-[#FEF7E6] p-3 text-[#854700]">
                  {preview.warnings.map((w, i) => (
                    <p key={i} className="flex items-start gap-1.5">
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      <span>{w}</span>
                    </p>
                  ))}
                </div>
              )}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block font-medium text-[#4B606B]">Prices in this export are:</label>
                  <select
                    value={taxBasis}
                    onChange={(e) => setTaxBasis(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#DCE5EA] bg-white px-2.5 py-1.5 text-xs"
                  >
                    <option value="exclusive">Tax-exclusive (before GST)</option>
                    <option value="inclusive">Tax-inclusive (back out GST)</option>
                  </select>
                </div>
                <div>
                  <label className="block font-medium text-[#4B606B]">Save column mapping as:</label>
                  <input
                    type="text"
                    value={saveMappingName}
                    onChange={(e) => setSaveMappingName(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#DCE5EA] bg-white px-2.5 py-1.5 text-xs"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => {
                    setSelectedFile(null);
                    setPreview(null);
                  }}
                  className="rounded-lg border border-[#DCE5EA] bg-white px-3 py-1.5 font-medium text-[#4B606B]"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleCommit}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#00685D] px-4 py-1.5 font-semibold text-white hover:bg-[#005249]"
                >
                  <Upload className="h-3.5 w-3.5" />
                  Confirm & reconcile upload
                </button>
              </div>
            </div>
          )}
        </section>

        {/* Daily Reconciliation Bridge */}
        {reconDays.length > 0 && (
          <section className="rounded-xl border border-[#DCE5EA] bg-white p-4">
            <h2 className="text-sm font-semibold text-[#172C35]">Daily close reconciliation (last 14 days)</h2>
            <p className="mt-0.5 text-xs text-[#4B606B]">
              Verifies uploaded fulfilled item lines match your POS Daily close totals on the same basis.
            </p>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs tabular-nums">
                <thead className="border-b border-[#DCE5EA] bg-[#F7F9FA] text-[#4B606B]">
                  <tr>
                    <th className="px-2.5 py-2 font-medium">Date</th>
                    <th className="px-2.5 py-2 font-medium">Status</th>
                    <th className="px-2.5 py-2 text-right font-medium">Close total</th>
                    <th className="px-2.5 py-2 text-right font-medium">Imported orders</th>
                    <th className="px-2.5 py-2 text-right font-medium">Difference</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EAF0F3]">
                  {reconDays.map((r) => (
                    <tr key={r.business_date}>
                      <td className="px-2.5 py-2 font-medium text-[#172C35]">{formatShortDate(r.business_date)}</td>
                      <td className="px-2.5 py-2">
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            r.status === "reconciled"
                              ? "bg-[#E6F4F1] text-[#00685D]"
                              : "bg-[#FEF7E6] text-[#854700]"
                          }`}
                        >
                          {r.status === "reconciled" && <ShieldCheck className="h-3 w-3" />}
                          {r.status.replace(/_/g, " ")}
                        </span>
                      </td>
                      <td className="px-2.5 py-2 text-right">
                        {r.control_net_sales_inr !== null ? formatINR(r.control_net_sales_inr) : "—"}
                      </td>
                      <td className="px-2.5 py-2 text-right">{formatINR(r.orders_net_sales_inr)}</td>
                      <td className="px-2.5 py-2 text-right font-medium">
                        {r.variance_inr !== null ? formatINR(r.variance_inr, true) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* Upload History */}
        {history && history.uploads.length > 0 && (
          <section className="rounded-xl border border-[#DCE5EA] bg-white p-4">
            <h2 className="text-sm font-semibold text-[#172C35]">Upload history</h2>
            <div className="mt-2 divide-y divide-[#EAF0F3] text-xs">
              {history.uploads.map((u) => (
                <div key={u.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <div>
                    <p className="font-medium text-[#172C35]">{u.filename}</p>
                    <p className="text-[#4B606B]">
                      {u.rows_imported} imported · {u.rows_skipped_dupe} duplicates skipped · {u.rows_errored} errors
                      {u.date_min && u.date_max ? ` · ${formatShortDate(u.date_min)}–${formatShortDate(u.date_max)}` : ""}
                    </p>
                  </div>
                  <span className="rounded-full bg-[#EAF3FA] px-2.5 py-0.5 font-medium capitalize text-[#172C35]">
                    {u.status}
                  </span>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Outlet Assumptions, Privacy & Data Deletion */}
        {settings && (
          <section className="rounded-xl border border-[#DCE5EA] bg-white p-5">
            <h2 className="text-sm font-semibold text-[#172C35]">Outlet defaults, privacy & retention</h2>
            <form onSubmit={handleSaveSettings} className="mt-3 space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div>
                  <label className="block font-medium text-[#4B606B]">Swiggy default fee %</label>
                  <input
                    type="number"
                    step="0.5"
                    value={swiggyPct}
                    onChange={(e) => setSwiggyPct(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-2.5 py-1.5 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block font-medium text-[#4B606B]">Zomato default fee %</label>
                  <input
                    type="number"
                    step="0.5"
                    value={zomatoPct}
                    onChange={(e) => setZomatoPct(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-2.5 py-1.5 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block font-medium text-[#4B606B]">Monthly fixed costs (₹, optional)</label>
                  <input
                    type="number"
                    placeholder="Unlocks Tier 4b"
                    value={fixedExp}
                    onChange={(e) => setFixedExp(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-2.5 py-1.5 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block font-medium text-[#4B606B]">Auto-delete raw files (days)</label>
                  <input
                    type="number"
                    min="0"
                    max="30"
                    value={retentionDays}
                    onChange={(e) => setRetentionDays(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-2.5 py-1.5 tabular-nums"
                  />
                </div>
              </div>

              <label className="flex items-start gap-2 rounded-lg bg-[#F7F9FA] p-3 text-xs text-[#4B606B]">
                <input
                  type="checkbox"
                  checked={aiConsent}
                  onChange={(e) => setAiConsent(e.target.checked)}
                  className="mt-0.5"
                />
                <span>
                  <strong className="text-[#172C35]">Optional Gemini phrasing consent (OFF by default):</strong>{" "}
                  Allow de-identified, pre-verified brief text to be phrased via Google Gemini API. All rupee
                  figures are validated deterministically against source math.
                </span>
              </label>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                <button
                  type="submit"
                  className="rounded-lg bg-[#00685D] px-4 py-2 text-xs font-semibold text-white hover:bg-[#005249]"
                >
                  {settingsSaved ? "Settings saved!" : "Save settings"}
                </button>

                <button
                  type="button"
                  onClick={handlePurgeAll}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 px-3 py-2 text-xs font-medium text-red-700 hover:bg-red-50"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Delete all business data
                </button>
              </div>
            </form>
          </section>
        )}
      </div>
    </AppShell>
  );
}
