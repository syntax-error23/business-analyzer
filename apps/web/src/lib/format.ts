/** Indian Rupee & concise date formatting utilities for aligned tabular figures. */

export function formatINR(amount: number | null | undefined, signed = false): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return "Unavailable";
  }
  const rounded = Math.round(amount);
  const absVal = Math.abs(rounded);
  const formatted = new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 0,
  }).format(absVal);

  if (rounded < 0) return `-₹${formatted}`;
  if (signed && rounded > 0) return `+₹${formatted}`;
  return `₹${formatted}`;
}

export function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const dt = new Date(`${iso.slice(0, 10)}T00:00:00`);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}

export function channelLabel(channel: string): string {
  const map: Record<string, string> = {
    all: "All channels",
    dine_in: "Dine-in",
    takeaway: "Takeaway",
    swiggy: "Swiggy",
    zomato: "Zomato",
    other_delivery: "Other delivery",
    unknown: "Unlabelled",
  };
  return map[channel] || channel;
}
