import { useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  ArrowDownRight,
  ArrowUpRight,
  ChartPie,
  IndianRupee,
  ReceiptText,
  ShoppingBag,
} from "lucide-react";
import { formatINR, formatShortDate, channelLabel } from "@/lib/format";
export type Day = {
  date: string;
  weekday: string;
  net_sales_inr: number;
  fulfilled_bills: number | null;
  open_status: string;
  note: string;
};
type Period = {
  net_sales_inr: number;
  fulfilled_bills: number | null;
  aov_inr: number | null;
  covered_direct_contribution_paise: number;
  cost_coverage_pct: number;
};
type Channel = { channel: string; net_sales_inr: number };
export type Snapshot = {
  period_start: string;
  period_end: string;
  compare_start: string;
  compare_end: string;
  daily_series: Day[];
  channels: Channel[];
  waterfall: { current: Period; prior: Period };
  reconciliation: { overall_status: string; summary: string };
  completeness: {
    cost_coverage_pct: number;
    costed_items_count: number;
    total_active_items_count: number;
  };
  comparison: { volume_effect_inr: number | null; aov_effect_inr: number | null };
};
export function Highlights({ snap }: { snap: Snapshot }) {
  const { current: c, prior: p } = snap.waterfall;
  const stats = [
    { label: "Net sales", icon: IndianRupee, value: c.net_sales_inr, before: p.net_sales_inr },
    { label: "Total orders", icon: ShoppingBag, value: c.fulfilled_bills, before: p.fulfilled_bills },
    { label: "Avg. order value", icon: ReceiptText, value: c.aov_inr, before: p.aov_inr },
    {
      label: "Contribution",
      icon: ChartPie,
      value: c.cost_coverage_pct ? c.covered_direct_contribution_paise / 100 : null,
      before:
        p.cost_coverage_pct === c.cost_coverage_pct ? p.covered_direct_contribution_paise / 100 : null,
    },
  ];
  const comparable =
    snap.daily_series.filter((d) => d.date >= snap.compare_start && d.open_status !== "unknown")
      .length === 14;
  return (
    <div className="highlights">
      {stats.map(({ label, icon: Icon, value, before }, i) => {
        const change =
          comparable && value != null && before != null && before > 0
            ? Math.round(((value - before) * 1000) / before) / 10
            : null;
        return (
          <div className="stat" key={label}>
            <div className="row">
              <span>
                <Icon size={18} />
              </span>
              {label}
            </div>
            <div className="value">
              {value == null ? "—" : i === 1 ? value.toLocaleString("en-IN") : formatINR(value)}
            </div>
            <small>
              {change != null && (
                <b className={change < 0 ? "loss" : ""}>
                  {change < 0 ? (
                    <ArrowDownRight size={14} />
                  ) : change > 0 ? (
                    <ArrowUpRight size={14} />
                  ) : null}
                  {Math.abs(change)}%
                </b>
              )}
              {i === 3
                ? `${c.cost_coverage_pct}% cost coverage`
                : change != null
                  ? "vs last week"
                  : value == null
                    ? "Needs bill data"
                    : "No full comparison"}
            </small>
          </div>
        );
      })}
    </div>
  );
}

export function Trend({ days }: { days: Day[] }) {
  const [metric, setMetric] = useState<"net_sales_inr" | "fulfilled_bills">("net_sales_inr");
  const money = metric === "net_sales_inr";
  const fmt = (v: number) => (money ? formatINR(v) : v.toLocaleString("en-IN"));
  const points = days.slice(-7).map((d, i, list) => {
    const prior = days[days.length - list.length + i - 7];
    return {
      ...d,
      now: d.open_status === "unknown" ? null : d[metric],
      prev: prior?.open_status === "unknown" ? null : prior?.[metric],
      prior: prior?.date,
    };
  });
  const compare = points.some((d) => d.prev != null);
  return (
    <section className="panel trend">
      <div className="row apart">
        <h2>Daily performance</h2>
        <div className="segments">
          <button aria-pressed={money} onClick={() => setMetric("net_sales_inr")}>
            Sales
          </button>
          <button
            aria-pressed={!money}
            disabled={!days.some((d) => d.fulfilled_bills != null)}
            onClick={() => setMetric("fulfilled_bills")}
          >
            Orders
          </button>
        </div>
      </div>
      <div className="legend">
        <span>This week</span>
        {compare && <span>Last week</span>}
      </div>
      <div className="plot" key={metric}>
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <AreaChart
            accessibilityLayer
            data={points}
            margin={{ top: 12, right: 14, left: 0, bottom: 0 }}
          >
            <defs>
              <linearGradient id="wash" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#61b689" stopOpacity=".36" />
                <stop offset="100%" stopColor="#61b689" stopOpacity=".01" />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} stroke="#e4e9e2" strokeDasharray="4 4" />
            <XAxis
              dataKey="weekday"
              axisLine={false}
              tickLine={false}
              tickMargin={10}
              fontSize={12}
              interval={0}
              stroke="#636e67"
            />
            <YAxis
              axisLine={false}
              tickLine={false}
              tickMargin={7}
              width={54}
              fontSize={11}
              stroke="#636e67"
              tickFormatter={(v) => (money ? "₹" : "") + (v >= 1000 ? +(v / 1000).toFixed(1) + "k" : v)}
            />
            <Tooltip
              isAnimationActive={false}
              content={({ active, payload }) => {
                const d = payload?.[0]?.payload;
                return active && d ? (
                  <div className="tip">
                    <b>
                      {formatShortDate(d.date)} · {d.now == null ? "No data" : fmt(d.now)}
                    </b>
                    {d.prev != null && (
                      <p>
                        {formatShortDate(d.prior)} · {fmt(d.prev)}
                      </p>
                    )}
                    {d.note && <p>{d.note}</p>}
                  </div>
                ) : null;
              }}
            />
            <Area
              dataKey="prev"
              type="monotone"
              isAnimationActive={false}
              stroke="#b3b9af"
              strokeWidth={2}
              strokeDasharray="6 5"
              fill="none"
            />
            <Area
              dataKey="now"
              type="monotone"
              stroke="#217958"
              strokeWidth={3}
              dot={{ r: 3.5, fill: "white", strokeWidth: 2 }}
              activeDot={{ r: 6 }}
              fill="url(#wash)"
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>Daily {money ? "sales" : "orders"}</caption>
        <tbody>
          {points.map((d) => (
            <tr key={d.date}>
              <th>{d.date}</th>
              <td>{d.now ?? "Missing"}</td>
              <td>{d.prev ?? "Missing"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
const palette = ["#24644f", "#edb459", "#e48665", "#8cbcb1", "#a494ca", "#597f98"];
export function Mix({ channels }: { channels: Channel[] }) {
  const [active, setActive] = useState(-1);
  const total = channels.reduce((n, ch) => n + ch.net_sales_inr, 0);
  const selected = channels[active];
  let offset = 0;
  return (
    <section className="panel mix">
      <div className="row apart">
        <h2>Sales by channel</h2>
        <small>Last 30 days</small>
      </div>
      {total > 0 ? (
        <div className="mix-content">
          <div className="donut">
            <svg viewBox="0 0 120 120" aria-hidden="true">
              {channels.map((c, i) => {
                const share = (100 * c.net_sales_inr) / total,
                  start = offset;
                offset += share;
                return (
                  <circle
                    key={c.channel}
                    cx={60}
                    cy={60}
                    r={50}
                    pathLength="100"
                    fill="none"
                    stroke={palette[i]}
                    strokeWidth={active === i ? 17 : 13}
                    strokeDasharray={`${Math.max(0, share - (share === 100 ? 0 : Math.min(0.65, share / 4)))} 100`}
                    strokeDashoffset={-start}
                    transform="rotate(-90 60 60)"
                    onMouseEnter={() => setActive(i)}
                    onMouseLeave={() => setActive(-1)}
                  />
                );
              })}
            </svg>
            <div>
              <small>{selected ? channelLabel(selected.channel) : "Net sales"}</small>
              <b>{formatINR(selected?.net_sales_inr ?? total)}</b>
            </div>
          </div>
          <div>
            {channels.map((c, i) => (
              <button
                key={c.channel}
                aria-pressed={i === active}
                onClick={() => setActive(i === active ? -1 : i)}
                className="channel"
              >
                <i style={{ background: palette[i] }} />
                {channelLabel(c.channel)}
                <b>{+((100 * c.net_sales_inr) / total).toFixed(1)}%</b>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <p className="empty">Upload itemised sales with order channels to see the breakdown.</p>
      )}
    </section>
  );
}
