"use client";
import { useEffect, useState } from "react";
import { Dialog } from "./AppShell";
import { apiFetch } from "@/lib/api";
import { channelLabel, formatINR } from "@/lib/format";

const fields = {
  ingredient_cost_inr: "Ingredients",
  packaging_cost_inr: "Packaging",
  other_variable_cost_inr: "Other costs",
  lower_total_cost_inr: "Low estimate (optional)",
  upper_total_cost_inr: "High estimate (optional)",
};
type Cost = Record<keyof typeof fields, number | null> & {
  channel: string;
  effective_from: string;
  effective_to: string | null;
};
type Item = {
  menu_item_id: string;
  item_name: string;
  size_variant: string;
  standard_price_inr: number;
  category: string;
};
export function CostEditorModal({
  item,
  onClose,
  onSaved,
  initialChannel,
}: {
  item: Item;
  initialChannel: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [costs, setCosts] = useState<Cost[] | null>(null),
    [channel, setChannel] = useState(initialChannel);
  const [saving, setSaving] = useState(false),
    [error, setError] = useState("");
  const [date, setDate] = useState(() =>
    new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Kolkata" }),
  );
  useEffect(() => {
    const controller = new AbortController();
    apiFetch<{ items: { id: string; costs: Cost[] }[] }>("/api/menu/items", {
      signal: controller.signal,
    })
      .then((r) => {
        const entry = r.items.find((m) => m.id === item.menu_item_id);
        if (!entry) throw Error("Menu item no longer available.");
        if (
          initialChannel === "all" &&
          entry.costs.length &&
          !entry.costs.some((c) => c.channel === "all")
        ) {
          setChannel(entry.costs[0].channel);
        }
        setCosts(entry.costs);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [item.menu_item_id, initialChannel]);
  const lookup = (scope: string) =>
    costs?.find(
      (c) =>
        c.channel === scope && c.effective_from <= date && (!c.effective_to || c.effective_to >= date),
    );
  const current = lookup(channel) ?? lookup("all");
  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSaving(true);
    setError("");
    const form = new FormData(e.currentTarget);
    const amounts = Object.fromEntries(
      Object.keys(fields).map((key) => [key, form.get(key) === "" ? null : Number(form.get(key))]),
    );
    try {
      await apiFetch("/api/menu/items/" + item.menu_item_id + "/cost", {
        method: "PUT",
        body: JSON.stringify({
          channel,
          effective_from: date,
          ...amounts,
          category: form.get("category"),
          cost_source: "owner_estimate",
        }),
      });
      onSaved();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn’t save cost");
      setSaving(false);
    }
  }
  return (
    <Dialog title="Edit unit costs" onClose={onClose}>
      <form className="plan" onSubmit={save}>
        <h2>
          {item.item_name} {item.size_variant}
        </h2>
        <p>Menu price {formatINR(item.standard_price_inr)} · Costs in ₹ per serving</p>
        {costs && (
          <>
            <label>
              Channel
              <select value={channel} onChange={(e) => setChannel(e.target.value)}>
                {["all", "dine_in", "takeaway", "swiggy", "zomato", "other_delivery"].map((ch) => (
                  <option key={ch} value={ch}>
                    {channelLabel(ch)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Effective from
              <input type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
            </label>
            <p>
              {current
                ? "Showing " +
                  channelLabel(current.channel) +
                  " costs from " +
                  current.effective_from +
                  "."
                : "No saved costs for this date."}{" "}
              Changing the date or channel reloads the saved values.
            </p>
            <div key={channel + date} className="grid grid-cols-2 gap-x-4">
              <label>
                Category
                <input name="category" required defaultValue={item.category} />
              </label>
              {(Object.keys(fields) as (keyof typeof fields)[]).map((key, i) => (
                <label key={key}>
                  {fields[key]}
                  <input
                    type="number"
                    min={0}
                    step=".01"
                    required={i < 3}
                    name={key}
                    defaultValue={current?.[key] ?? (i === 2 ? 0 : "")}
                  />
                </label>
              ))}
            </div>
          </>
        )}
        {error && <div role="alert">{error}</div>}
        <button className="button mt-5" disabled={saving || !costs}>
          {saving
            ? "Saving…"
            : costs
              ? "Save and recalculate"
              : error
                ? "Costs unavailable"
                : "Loading costs…"}
        </button>
      </form>
    </Dialog>
  );
}
