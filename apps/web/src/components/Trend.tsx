import { useState, useRef } from "react";
import { motion, useReducedMotion, useInView } from "motion/react";
import { formatINR, formatShortDate } from "@/lib/format";
import type { Day } from "./WeeklyCharts";

const metrics = ["Sales", "Orders", "Avg. bill"] as const;
type Metric = (typeof metrics)[number];

function reading(day: Day | undefined, metric: Metric) {
  if (!day || day.open_status === "unknown") return null;
  if (metric === "Sales") return day.net_sales_inr;
  if (metric === "Orders") return day.fulfilled_bills;
  return day.fulfilled_bills ? day.net_sales_inr / day.fulfilled_bills : null;
}

// Keep gaps for missing days. Horizontal tangents at each day keep the curve
// within the measured range, including when adjacent points are flat.
function paths(values: (number | null)[], floor: number) {
  const step = 100 / Math.max(1, values.length - 1);
  let line = "",
    area = "",
    start = 0,
    segment = "";
  values.forEach((v, i) => {
    if (v === null) return;
    const x = i * step;
    if (!segment) {
      start = x;
      segment = `M${x} ${v}`;
    } else {
      const mid = x - step / 2;
      segment += `C${mid} ${values[i - 1]} ${mid} ${v} ${x} ${v}`;
    }
    if (values[i + 1] == null) {
      line += segment;
      area += segment + `L${x} ${floor} L${start} ${floor} Z`;
      segment = "";
    }
  });
  return { line, area, key: values.map((v) => (v === null ? "_" : "x")).join("") };
}

export function Trend({ days }: { days: Day[] }) {
  const [metric, setMetric] = useState<Metric>("Sales");
  const [hover, setHover] = useState<number | null>(null);
  const [compare, setCompare] = useState(true);
  const reduced = useReducedMotion();
  const plot = useRef<HTMLDivElement>(null);
  const visible = useInView(plot, { once: true, amount: 0.15 });
  const fmt = (v: number | null) =>
    v === null ? "No data" : metric === "Orders" ? v.toLocaleString("en-IN") : formatINR(v);
  const points = days.slice(-7).map((day, i, list) => {
    const prior = days[days.length - list.length + i - 7];
    return {
      ...day,
      current: reading(day, metric),
      prior: reading(prior, metric),
      prevDate: prior?.date,
    };
  });
  const all = points.flatMap((p) => [p.current ?? 0, p.prior ?? 0]);
  const min = Math.min(0, ...all),
    max = Math.max(1, ...all);
  const unit = 10 ** Math.max(0, Math.floor(Math.log10((max - min) / 4)));
  const step = Math.max(1, Math.floor(unit / 4));
  const tick = Math.ceil((max - min) / 4 / step) * step;
  const low = Math.floor(min / tick) * tick,
    high = Math.max(low + 4 * tick, Math.ceil(max / tick) * tick);
  const scale = (v: number | null) => (v === null ? null : (100 * (high - v)) / (high - low));
  const current = paths(
    points.map((p) => scale(p.current)),
    scale(0)!,
  );
  const prior = paths(
    points.map((p) => scale(p.prior)),
    scale(0)!,
  );
  const active = hover == null ? null : points[hover];
  const duration = reduced ? 0 : 0.48;
  const transition = { duration, ease: [0.22, 0.8, 0.25, 1] as const };
  const at = (i: number) => (100 * i) / Math.max(1, points.length - 1) + "%";
  return (
    <section className="trend">
      <div className="row apart">
        <h2>Daily performance</h2>
        <div className="segments">
          {metrics.map((label) => (
            <button
              key={label}
              aria-pressed={label === metric}
              disabled={label !== "Sales" && !days.some((d) => d.fulfilled_bills != null)}
              onClick={() => setMetric(label)}
            >
              {label}
              {metric === label && (
                <motion.span
                  layoutId="metric"
                  className="underline-track"
                  transition={{ type: "spring", stiffness: 400, damping: 34 }}
                />
              )}
            </button>
          ))}
        </div>
      </div>
      <div className="legend">
        <span>
          {active ? (
            <>
              {formatShortDate(active.date)} <b>{fmt(active.current)}</b>
            </>
          ) : (
            "This week"
          )}
        </span>
        {prior.line && (
          <button
            aria-pressed={compare}
            aria-label="Compare last week"
            onClick={() => setCompare(!compare)}
          >
            {active && compare ? (
              <>
                {formatShortDate(active.prevDate)} <b>{fmt(active.prior)}</b>
              </>
            ) : (
              "Last week"
            )}
          </button>
        )}
      </div>
      <div ref={plot} className={visible || reduced ? "plot" : "plot awaiting-chart"}>
        {Array.from({ length: 1 + Math.round((high - low) / tick) }, (_, i) => {
          const v = high - i * tick;
          return (
            <div className="plot-rule" key={i} style={{ top: scale(v) + "%" }}>
              <span>
                {metric !== "Orders" ? "₹" : ""}
                {Math.abs(v) >= 1000 ? +(v / 1000).toFixed(2) + "k" : v}
              </span>
            </div>
          );
        })}
        <div
          className="scrubber"
          onPointerMove={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            setHover(
              Math.max(
                0,
                Math.min(
                  points.length - 1,
                  Math.round(((e.clientX - rect.left) / rect.width) * (points.length - 1)),
                ),
              ),
            );
          }}
          onPointerLeave={(e) => {
            if (e.pointerType !== "touch") setHover(null);
          }}
          onBlur={() => setHover(null)}
        >
          <svg className="curves" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            <defs>
              <linearGradient id="wash" x2="0" y2="1">
                <stop stopColor="var(--wash)" stopOpacity=".32" />
                <stop offset="1" stopColor="#80b991" stopOpacity=".02" />
              </linearGradient>
            </defs>
            {current.area && (
              <motion.path
                key={"area" + current.key}
                initial={false}
                animate={{ d: current.area }}
                transition={transition}
                fill="url(#wash)"
              />
            )}
            {prior.line && (
              <motion.path
                key={"prior" + prior.key}
                initial={false}
                animate={{ d: prior.line, opacity: compare ? 1 : 0 }}
                transition={transition}
                vectorEffect="non-scaling-stroke"
                fill="none"
                stroke="#b3a78e"
                strokeWidth="2"
                strokeDasharray="5 6"
              />
            )}
            {current.line && (
              <motion.path
                key={current.key}
                initial={false}
                animate={{ d: current.line }}
                transition={transition}
                vectorEffect="non-scaling-stroke"
                fill="none"
                stroke="var(--trend)"
                strokeWidth="3"
              />
            )}
          </svg>
          <motion.div
            className="guide"
            initial={false}
            animate={{ opacity: active ? 1 : 0, left: at(hover ?? 0) }}
            transition={reduced ? { duration: 0 } : { type: "spring", stiffness: 550, damping: 40 }}
          />
          {points.map((point, i) => (
            <button
              type="button"
              className="day"
              key={point.date}
              style={{ left: at(i) }}
              aria-label={
                formatShortDate(point.date) +
                " " +
                metric +
                " " +
                fmt(point.current) +
                ", last week " +
                fmt(point.prior) +
                " " +
                (point.note ?? "")
              }
              aria-pressed={i === hover}
              onFocus={() => setHover(i)}
              onClick={() => setHover(i)}
              onKeyDown={(e) => {
                if (e.key === "Escape") setHover(null);
                if (e.key === "ArrowRight")
                  (e.currentTarget.nextElementSibling as HTMLButtonElement | null)?.focus();
                if (e.key === "ArrowLeft")
                  (e.currentTarget.previousElementSibling as HTMLButtonElement | null)?.focus();
              }}
            >
              {point.prior != null && (
                <motion.i
                  className="previous-dot"
                  initial={false}
                  animate={{
                    top: scale(point.prior) + "%",
                    opacity:
                      compare &&
                      (i === hover || (points[i - 1]?.prior == null && points[i + 1]?.prior == null))
                        ? 1
                        : 0,
                  }}
                  transition={transition}
                />
              )}
              {point.current != null && (
                <motion.i
                  initial={false}
                  animate={{ top: scale(point.current) + "%" }}
                  transition={transition}
                />
              )}
              <span>{point.weekday}</span>
            </button>
          ))}
        </div>
      </div>
      {active?.note && <small>{active.note}</small>}
    </section>
  );
}
