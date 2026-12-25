import { useState, useRef } from "react";
import { motion, useInView, useReducedMotion } from "motion/react";
import {
  ArrowDownRight,
  ArrowUpRight,
  ChartPie,
  IndianRupee,
  ReceiptText,
  ShoppingBag,
} from "lucide-react";
import { formatINR, channelLabel } from "@/lib/format";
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
        const display = value == null ? "—" : i === 1 ? value.toLocaleString("en-IN") : formatINR(value);
        return (
          <div className="stat" key={label}>
            <div className="row">
              <span>
                <Icon size={18} />
              </span>
              {label}
            </div>
            <div className="value" key={display}>
              <span className="sr-only">{display}</span>
              {Array.from(display, (digit, index) => (
                <span
                  aria-hidden="true"
                  key={index}
                  style={{ animationDelay: 80 + i * 55 + index * 28 + "ms" }}
                >
                  {digit}
                </span>
              ))}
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

const palette = ["var(--chart-green)", "#edb459", "#e48665", "#8cbcb1", "#a494ca", "#597f98"];
export function Mix({ channels }: { channels: Channel[] }) {
  const donut = useRef<HTMLDivElement>(null);
  const visible = useInView(donut, { once: true, amount: 0.15 });
  const reduced = useReducedMotion();
  const [pinned, setPinned] = useState(-1);
  const [preview, setPreview] = useState(-1);
  const active = preview === -1 ? pinned : preview;
  const pin = (i: number) => {
    setPinned(i === pinned ? -1 : i);
    setPreview(-1);
  };
  const total = channels.reduce((n, ch) => n + ch.net_sales_inr, 0);
  const selected = channels[active];
  let offset = 0;
  return (
    <section className="mix">
      <div className="row apart">
        <h2>Sales by channel</h2>
        <small>Last 30 days</small>
      </div>
      {total > 0 ? (
        <div className="mix-content">
          <div ref={donut} className={visible || reduced ? "donut" : "donut awaiting-chart"}>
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
                    stroke={palette[i % palette.length]}
                    opacity={active < 0 || i === active ? 1 : 0.45}
                    strokeWidth={active === i ? 17 : 13}
                    strokeDasharray={`${Math.max(0, share - (share === 100 ? 0 : Math.min(0.65, share / 4)))} 100`}
                    strokeDashoffset={-start}
                    transform="rotate(-90 60 60)"
                    onMouseEnter={() => setPreview(i)}
                    onClick={() => pin(i)}
                    onMouseLeave={() => setPreview(-1)}
                  />
                );
              })}
            </svg>
            <motion.div
              key={active}
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2 }}
            >
              <small>{selected ? channelLabel(selected.channel) : "Net sales"}</small>
              <b>{formatINR(selected?.net_sales_inr ?? total)}</b>
            </motion.div>
          </div>
          <div>
            {channels.map((c, i) => (
              <button
                key={c.channel}
                aria-pressed={i === pinned}
                data-highlight={i === active}
                onMouseEnter={() => setPreview(i)}
                onMouseLeave={() => setPreview(-1)}
                onFocus={() => setPreview(i)}
                onBlur={() => setPreview(-1)}
                onClick={() => pin(i)}
                className="channel"
              >
                <i style={{ background: palette[i % palette.length] }} />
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
