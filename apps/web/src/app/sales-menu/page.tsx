"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Edit3, MessageSquarePlus, ShieldAlert } from "lucide-react";
import { Bar, BarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppShell } from "@/components/AppShell";
import { CostEditorModal } from "@/components/CostEditorModal";
import { ApiError, apiFetch } from "@/lib/api";
import { channelLabel, formatINR, formatShortDate } from "@/lib/format";

interface MenuMatrixItem {
  menu_item_id: string;
  item_name: string;
  size_variant: string;
  category: string;
  standard_price_inr: number;
  qty_sold: number;
  net_sales_inr: number;
  realised_revenue_inr: number;
  discount_rate_pct: number;
  is_costed: boolean;
  unit_cm_inr: number | null;
  category_wacm_inr: number | null;
  total_cm_inr: number | null;
  quadrant: string;
  owner_label: string;
  cost_sensitivity_stable: boolean;
  by_channel: Record<string, { qty: number; discount_pct: number; unit_cm_inr: number | null }>;
}

interface SalesMenuPayload {
  data_tier: string;
  outlet: { id: string; name: string; tax_basis: string };
  period: { start: string; end: string; menu_window_start: string } | null;
  completeness: {
    trading_days: number;
    cost_coverage_pct: number;
    costed_items_count: number;
    total_active_items_count: number;
    has_timestamps: boolean;
    has_channels: boolean;
  };
  waterfall: {
    current: {
      gross_revenue_inr: number;
      discounts_inr: number;
      net_sales_inr: number;
      commissions_inr: number;
      realised_revenue_inr: number;
      covered_direct_cost_inr: number;
      covered_direct_contribution_inr: number;
      cost_coverage_pct: number;
      estimated_operating_profit_inr: number | null;
    };
  } | null;
  channels: Array<{
    channel: string;
    fulfilled_bills: number | null;
    gross_revenue_inr: number;
    discount_inr: number;
    discount_rate_pct: number;
    net_sales_inr: number;
    commission_inr: number;
    commission_is_estimated: boolean;
    realised_revenue_inr: number;
    covered_contribution_inr: number;
    contribution_margin_pct: number | null;
    aov_inr: number | null;
  }>;
  menu_matrix: MenuMatrixItem[];
  hourly_demand: Array<{
    day_group: string;
    hour: number;
    hour_label: string;
    open_days: number;
    avg_orders_per_open_hour: number;
    avg_net_sales_per_open_hour_inr: number;
  }>;
  feedback_summary: {
    total_responses: number;
    recent_responses: number;
    avg_rating_recent: number | null;
    aspect_summary: Array<{
      aspect: string;
      positive_count: number;
      negative_count: number;
      negative_quotes: Array<{ date: string | null; rating: number | null; quote: string }>;
      positive_quotes: Array<{ date: string | null; rating: number | null; quote: string }>;
    }>;
    praised_items: Array<{ item_name: string; positive_mentions: number }>;
  };
}

export default function SalesMenuPage() {
  const router = useRouter();
  const [data, setData] = useState<SalesMenuPayload | null>(null);
  const [userEmail, setUserEmail] = useState("");
  const [channel, setChannel] = useState("all");
  const [categoryFilter, setCategoryFilter] = useState("All");
  const [editingItem, setEditingItem] = useState<MenuMatrixItem | null>(null);
  const [fbText, setFbText] = useState("");
  const [fbRating, setFbRating] = useState("4");
  const [fbSaving, setFbSaving] = useState(false);
  const [showFbForm, setShowFbForm] = useState(false);

  async function loadData(ch = channel) {
    try {
      const [me, res] = await Promise.all([
        apiFetch<{ email: string }>("/api/auth/me"),
        apiFetch<SalesMenuPayload>(`/api/analytics/sales-menu?channel=${encodeURIComponent(ch)}`),
      ]);
      setUserEmail(me.email);
      setData(res);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
      }
    }
  }

  useEffect(() => {
    loadData(channel);
  }, [channel]);

  async function handleAddFeedback(e: React.FormEvent) {
    e.preventDefault();
    if (!fbText.trim()) return;
    setFbSaving(true);
    try {
      await apiFetch("/api/feedback/import", {
        method: "POST",
        body: JSON.stringify({
          entries: [
            {
              text: fbText.trim(),
              rating: Number(fbRating),
              feedback_date: new Date().toISOString().slice(0, 10),
              source: "first_party",
            },
          ],
        }),
      });
      setFbText("");
      setShowFbForm(false);
      await loadData(channel);
    } finally {
      setFbSaving(false);
    }
  }

  if (!data) {
    return (
      <AppShell>
        <div className="h-48 animate-pulse rounded-xl border border-[#DCE5EA] bg-white" />
      </AppShell>
    );
  }

  const wf = data.waterfall?.current;
  const categories = ["All", ...Array.from(new Set(data.menu_matrix.map((m) => m.category)))];
  const filteredMenu =
    categoryFilter === "All"
      ? data.menu_matrix
      : data.menu_matrix.filter((m) => m.category === categoryFilter);

  const badgeColors: Record<string, string> = {
    star: "bg-[#E6F4F1] text-[#00685D]",
    plowhorse: "bg-[#FEF7E6] text-[#854700]",
    puzzle: "bg-[#EAF3FA] text-[#172C35]",
    dog: "bg-[#F3F4F6] text-[#4B606B]",
    uncosted: "bg-[#FEF7E6] text-[#854700]",
  };

  return (
    <AppShell outletName={data.outlet.name} userEmail={userEmail}>
      <div className="space-y-5">
        {/* Header & channel filter */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-[#172C35]">Sales, channels & menu profit</h1>
            <p className="text-xs text-[#4B606B]">
              {data.period
                ? `30-day menu & channel window: ${formatShortDate(data.period.menu_window_start)}–${formatShortDate(data.period.end)} · Tax basis: ${data.outlet.tax_basis}`
                : "Upload sales data to populate analytics"}
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5 text-xs">
            {["all", "dine_in", "takeaway", "swiggy", "zomato"].map((ch) => (
              <button
                key={ch}
                type="button"
                onClick={() => setChannel(ch)}
                className={`rounded-lg px-3 py-1.5 font-medium transition-colors ${
                  channel === ch
                    ? "bg-[#172C35] text-white"
                    : "border border-[#DCE5EA] bg-white text-[#4B606B] hover:text-[#172C35]"
                }`}
              >
                {channelLabel(ch)}
              </button>
            ))}
          </div>
        </div>

        {/* 5-Level Financial Waterfall */}
        {wf && (
          <section className="rounded-xl border border-[#DCE5EA] bg-white p-4">
            <h2 className="text-sm font-semibold text-[#172C35]">
              Current-week financial waterfall (ex-GST)
            </h2>
            <p className="mt-0.5 text-xs text-[#4B606B]">
              Separates gross menu value, café discounts, delivery platform deductions, and direct item contribution.
            </p>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs sm:text-sm">
                <tbody className="divide-y divide-[#EAF0F3]">
                  <tr>
                    <td className="py-2 font-medium text-[#172C35]">1. Gross revenue (menu list value)</td>
                    <td className="py-2 text-right font-semibold tabular-nums">{formatINR(wf.gross_revenue_inr)}</td>
                  </tr>
                  <tr>
                    <td className="py-2 text-[#4B606B]">Less: Item & bill discounts</td>
                    <td className="py-2 text-right tabular-nums text-[#854700]">-{formatINR(wf.discounts_inr)}</td>
                  </tr>
                  <tr className="bg-[#F7F9FA]">
                    <td className="py-2 font-semibold text-[#172C35]">2. Net sales (ex-GST)</td>
                    <td className="py-2 text-right font-semibold tabular-nums">{formatINR(wf.net_sales_inr)}</td>
                  </tr>
                  <tr>
                    <td className="py-2 text-[#4B606B]">Less: Swiggy/Zomato commissions & fees</td>
                    <td className="py-2 text-right tabular-nums text-[#854700]">-{formatINR(wf.commissions_inr)}</td>
                  </tr>
                  <tr className="bg-[#F7F9FA]">
                    <td className="py-2 font-semibold text-[#172C35]">3. Realised revenue (after platform deductions)</td>
                    <td className="py-2 text-right font-semibold tabular-nums">{formatINR(wf.realised_revenue_inr)}</td>
                  </tr>
                  <tr>
                    <td className="py-2 text-[#4B606B]">
                      Less: Direct ingredient & packaging cost ({wf.cost_coverage_pct}% of sales costed)
                    </td>
                    <td className="py-2 text-right tabular-nums text-[#4B606B]">
                      {wf.cost_coverage_pct > 0 ? `-${formatINR(wf.covered_direct_cost_inr)}` : "Add costs"}
                    </td>
                  </tr>
                  <tr className="bg-[#EAF3FA]">
                    <td className="py-2.5 font-semibold text-[#172C35]">
                      4. Covered direct contribution (before rent & payroll)
                    </td>
                    <td className="py-2.5 text-right font-bold tabular-nums text-[#00685D]">
                      {wf.cost_coverage_pct > 0 ? formatINR(wf.covered_direct_contribution_inr) : "Unavailable"}
                    </td>
                  </tr>
                  <tr>
                    <td className="py-2 text-[#4B606B]">5. Estimated operating profit (requires ≥80% costed + fixed expenses)</td>
                    <td className="py-2 text-right font-medium tabular-nums text-[#172C35]">
                      {wf.estimated_operating_profit_inr !== null
                        ? formatINR(wf.estimated_operating_profit_inr)
                        : "Enter monthly fixed costs in Uploads"}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* Channel Economics Breakdown */}
        {data.channels.length > 0 && (
          <section className="rounded-xl border border-[#DCE5EA] bg-white p-4">
            <h2 className="text-sm font-semibold text-[#172C35]">Channel economics (30 days)</h2>
            <p className="mt-0.5 text-xs text-[#4B606B]">
              Compare dine-in, takeaway, Swiggy and Zomato after discounts and platform deductions.
            </p>

            <div className="mt-4 h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={data.channels.map((c) => ({
                    name: channelLabel(c.channel),
                    "Net sales": c.net_sales_inr,
                    "Realised revenue": c.realised_revenue_inr,
                    "Covered contribution": c.covered_contribution_inr,
                  }))}
                >
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#4B606B" }} />
                  <YAxis tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} tick={{ fontSize: 11, fill: "#4B606B" }} width={46} />
                  <Tooltip formatter={(val: number) => formatINR(val)} />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Bar dataKey="Net sales" fill="#94A3B8" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Realised revenue" fill="#172C35" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Covered contribution" fill="#00685D" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#DCE5EA] bg-[#F7F9FA] text-[#4B606B]">
                  <tr>
                    <th className="px-2.5 py-2 font-medium">Channel</th>
                    <th className="px-2.5 py-2 text-right font-medium">Bills</th>
                    <th className="px-2.5 py-2 text-right font-medium">Disc %</th>
                    <th className="px-2.5 py-2 text-right font-medium">Net sales</th>
                    <th className="px-2.5 py-2 text-right font-medium">Platform fees</th>
                    <th className="px-2.5 py-2 text-right font-medium">Realised</th>
                    <th className="px-2.5 py-2 text-right font-medium">Margin %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#EAF0F3] tabular-nums">
                  {data.channels.map((c) => (
                    <tr key={c.channel}>
                      <td className="px-2.5 py-2 font-medium text-[#172C35]">{channelLabel(c.channel)}</td>
                      <td className="px-2.5 py-2 text-right text-[#4B606B]">{c.fulfilled_bills ?? "—"}</td>
                      <td className="px-2.5 py-2 text-right text-[#854700]">{c.discount_rate_pct}%</td>
                      <td className="px-2.5 py-2 text-right">{formatINR(c.net_sales_inr)}</td>
                      <td className="px-2.5 py-2 text-right text-[#4B606B]">
                        {formatINR(c.commission_inr)}
                        {c.commission_is_estimated ? "*" : ""}
                      </td>
                      <td className="px-2.5 py-2 text-right font-medium">{formatINR(c.realised_revenue_inr)}</td>
                      <td className="px-2.5 py-2 text-right font-semibold text-[#00685D]">
                        {c.contribution_margin_pct !== null ? `${c.contribution_margin_pct}%` : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-1.5 text-[11px] text-[#4B606B]">
                * Estimated using outlet default commission % where per-order settlement fees were not included.
              </p>
            </div>
          </section>
        )}

        {/* Menu Profitability Matrix + Inline Cost Entry */}
        <section className="rounded-xl border border-[#DCE5EA] bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#172C35]">
                Menu popularity vs contribution (30 days)
              </h2>
              <p className="text-xs text-[#4B606B]">
                Compared within each category ({data.completeness.costed_items_count}/{data.completeness.total_active_items_count} items costed ·{" "}
                {data.completeness.cost_coverage_pct}% of net sales). Tap any item to add or refine its direct cost.
              </p>
            </div>
            <div className="flex flex-wrap gap-1 text-xs">
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setCategoryFilter(cat)}
                  className={`rounded-md px-2.5 py-1 font-medium ${
                    categoryFilter === cat ? "bg-[#EAF3FA] text-[#172C35]" : "text-[#4B606B] hover:bg-[#F7F9FA]"
                  }`}
                >
                  {cat}
                </button>
              ))}
            </div>
          </div>

          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[#DCE5EA] bg-[#F7F9FA] text-[#4B606B]">
                <tr>
                  <th className="px-2.5 py-2 font-medium">Item</th>
                  <th className="px-2.5 py-2 font-medium">Role</th>
                  <th className="px-2.5 py-2 text-right font-medium">Units</th>
                  <th className="px-2.5 py-2 text-right font-medium">Net sales</th>
                  <th className="px-2.5 py-2 text-right font-medium">Unit profit</th>
                  <th className="px-2.5 py-2 text-right font-medium">Total profit</th>
                  <th className="px-2.5 py-2 text-right font-medium">Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EAF0F3] tabular-nums">
                {filteredMenu.map((item) => (
                  <tr key={item.menu_item_id} className="hover:bg-[#F7F9FA]">
                    <td className="px-2.5 py-2.5">
                      <p className="font-medium text-[#172C35]">{item.item_name}</p>
                      <p className="text-[11px] text-[#4B606B]">
                        {item.category} · {item.size_variant}
                        {!item.cost_sensitivity_stable && item.is_costed && (
                          <span className="ml-1.5 text-[#854700]">(sensitive to cost estimate)</span>
                        )}
                      </p>
                    </td>
                    <td className="px-2.5 py-2.5">
                      <span
                        className={`inline-block rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          badgeColors[item.quadrant] || "bg-gray-100"
                        }`}
                      >
                        {item.owner_label}
                      </span>
                    </td>
                    <td className="px-2.5 py-2.5 text-right">{item.qty_sold}</td>
                    <td className="px-2.5 py-2.5 text-right">{formatINR(item.net_sales_inr)}</td>
                    <td className="px-2.5 py-2.5 text-right font-medium">
                      {item.unit_cm_inr !== null ? formatINR(item.unit_cm_inr) : "—"}
                    </td>
                    <td className="px-2.5 py-2.5 text-right font-semibold text-[#00685D]">
                      {item.total_cm_inr !== null ? formatINR(item.total_cm_inr) : "—"}
                    </td>
                    <td className="px-2.5 py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => setEditingItem(item)}
                        className="inline-flex items-center gap-1 rounded border border-[#DCE5EA] bg-white px-2 py-1 text-[11px] font-medium text-[#00685D] hover:bg-[#EAF3FA]"
                      >
                        <Edit3 className="h-3 w-3" />
                        {item.is_costed ? "Edit" : "Add cost"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Open-Hour Demand Pattern */}
        {data.hourly_demand.length > 0 && (
          <section className="rounded-xl border border-[#DCE5EA] bg-white p-4">
            <h2 className="text-sm font-semibold text-[#172C35]">
              Average orders per open hour (Mon–Thu vs Sat–Sun)
            </h2>
            <p className="mt-0.5 text-xs text-[#4B606B]">
              Divided strictly by days the café operated; fixed rent is never allocated per hour.
            </p>
            <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
              {["Mon-Thu", "Sat-Sun"].map((grp) => {
                const rows = data.hourly_demand.filter((h) => h.day_group === grp);
                const maxOrders = Math.max(...rows.map((r) => r.avg_orders_per_open_hour), 1);
                return (
                  <div key={grp} className="rounded-lg border border-[#EAF0F3] p-3">
                    <p className="mb-2 text-xs font-semibold text-[#172C35]">{grp}</p>
                    <div className="space-y-1.5 text-xs">
                      {rows.map((r) => (
                        <div key={`${grp}-${r.hour}`} className="flex items-center gap-2 tabular-nums">
                          <span className="w-11 text-[#4B606B]">{r.hour_label}</span>
                          <div className="h-3 flex-1 overflow-hidden rounded bg-[#EAF3FA]">
                            <div
                              className="h-full rounded bg-[#00685D]"
                              style={{ width: `${Math.round((r.avg_orders_per_open_hour / maxOrders) * 100)}%` }}
                            />
                          </div>
                          <span className="w-14 text-right font-medium text-[#172C35]">
                            {r.avg_orders_per_open_hour}/hr
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {/* Optional First-Party Customer Feedback */}
        <section className="rounded-xl border border-[#DCE5EA] bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-[#172C35]">
                First-party customer feedback (optional evidence)
              </h2>
              <p className="text-xs text-[#4B606B]">
                {data.feedback_summary.recent_responses} de-identified responses in last 60 days
                {data.feedback_summary.avg_rating_recent
                  ? ` · Avg rating ${data.feedback_summary.avg_rating_recent}/5`
                  : ""}
                . Escalates only when 3+ comments cite the same theme.
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowFbForm((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#DCE5EA] px-3 py-1.5 text-xs font-medium text-[#00685D] hover:bg-[#F7F9FA]"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
              Add feedback note
            </button>
          </div>

          {showFbForm && (
            <form onSubmit={handleAddFeedback} className="mt-3 rounded-lg bg-[#F7F9FA] p-3 space-y-2 text-xs">
              <textarea
                rows={2}
                required
                value={fbText}
                onChange={(e) => setFbText(e.target.value)}
                placeholder="Paste de-identified customer comment (phone numbers & emails are automatically scrubbed)"
                className="w-full rounded-lg border border-[#DCE5EA] bg-white p-2 text-xs"
              />
              <div className="flex items-center justify-between">
                <select
                  value={fbRating}
                  onChange={(e) => setFbRating(e.target.value)}
                  className="rounded border border-[#DCE5EA] bg-white px-2 py-1 text-xs"
                >
                  {[5, 4, 3, 2, 1].map((r) => (
                    <option key={r} value={r}>
                      {r} Stars
                    </option>
                  ))}
                </select>
                <button
                  type="submit"
                  disabled={fbSaving}
                  className="rounded-lg bg-[#00685D] px-3 py-1.5 font-semibold text-white"
                >
                  {fbSaving ? "Saving..." : "Save & tag"}
                </button>
              </div>
            </form>
          )}

          {data.feedback_summary.aspect_summary.length > 0 && (
            <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              {data.feedback_summary.aspect_summary.slice(0, 4).map((asp) => (
                <div key={asp.aspect} className="rounded-lg border border-[#EAF0F3] p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold capitalize text-[#172C35]">
                      {asp.aspect.replace(/_/g, " ")}
                    </span>
                    <span className="tabular-nums text-[#4B606B]">
                      +{asp.positive_count} / -{asp.negative_count}
                    </span>
                  </div>
                  {asp.negative_quotes[0] && (
                    <p className="mt-1.5 flex items-start gap-1 text-[#854700]">
                      <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      <span>&ldquo;{asp.negative_quotes[0].quote}&rdquo;</span>
                    </p>
                  )}
                  {!asp.negative_quotes[0] && asp.positive_quotes[0] && (
                    <p className="mt-1.5 text-[#00685D]">
                      &ldquo;{asp.positive_quotes[0].quote}&rdquo;
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {editingItem && (
        <CostEditorModal
          item={editingItem}
          onClose={() => setEditingItem(null)}
          onSaved={() => loadData(channel)}
        />
      )}
    </AppShell>
  );
}
