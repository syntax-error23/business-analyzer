"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface CostEditorModalProps {
  item: {
    menu_item_id: string;
    item_name: string;
    size_variant: string;
    category: string;
    standard_price_inr: number;
  };
  onClose: () => void;
  onSaved: () => void;
}

export function CostEditorModal({ item, onClose, onSaved }: CostEditorModalProps) {
  const [channel, setChannel] = useState("all");
  const [ingredientCost, setIngredientCost] = useState("45");
  const [packagingCost, setPackagingCost] = useState("8");
  const [lowerCost, setLowerCost] = useState("");
  const [upperCost, setUpperCost] = useState("");
  const [category, setCategory] = useState(item.category);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await apiFetch(`/api/menu/items/${item.menu_item_id}/cost`, {
        method: "PUT",
        body: JSON.stringify({
          channel,
          ingredient_cost_inr: Number(ingredientCost || 0),
          packaging_cost_inr: Number(packagingCost || 0),
          lower_total_cost_inr: lowerCost ? Number(lowerCost) : null,
          upper_total_cost_inr: upperCost ? Number(upperCost) : null,
          category,
          cost_source: "owner_estimate",
        }),
      });
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save cost");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4">
      <div className="w-full max-w-md rounded-t-2xl bg-white p-5 shadow-xl sm:rounded-xl">
        <div className="flex items-start justify-between border-b border-[#EAF0F3] pb-3">
          <div>
            <h2 className="text-base font-semibold text-[#172C35]">
              Add direct cost — {item.item_name}
            </h2>
            <p className="text-xs text-[#4B606B]">
              {item.size_variant} · Listed price ₹{item.standard_price_inr} · Unlocks menu & channel profit
            </p>
          </div>
          <button type="button" onClick={onClose} className="rounded p-1 text-[#4B606B] hover:bg-[#F7F9FA]">
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-4 space-y-3 text-sm">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-[#4B606B]">Channel scope</label>
              <select
                value={channel}
                onChange={(e) => setChannel(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-2.5 py-2 text-sm"
              >
                <option value="all">All channels</option>
                <option value="dine_in">Dine-in</option>
                <option value="takeaway">Takeaway</option>
                <option value="swiggy">Swiggy</option>
                <option value="zomato">Zomato</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-[#4B606B]">Category</label>
              <input
                type="text"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-2.5 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-[#4B606B]">Ingredient cost (₹ / unit)</label>
              <input
                type="number"
                step="0.5"
                min="0"
                required
                value={ingredientCost}
                onChange={(e) => setIngredientCost(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-2.5 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#4B606B]">Packaging cost (₹ / unit)</label>
              <input
                type="number"
                step="0.5"
                min="0"
                value={packagingCost}
                onChange={(e) => setPackagingCost(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#DCE5EA] px-2.5 py-2 text-sm tabular-nums"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 rounded-lg bg-[#F7F9FA] p-3">
            <div>
              <label className="block text-xs font-medium text-[#4B606B]">Low total est. (₹, optional)</label>
              <input
                type="number"
                step="0.5"
                min="0"
                placeholder="e.g. 48"
                value={lowerCost}
                onChange={(e) => setLowerCost(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#DCE5EA] bg-white px-2.5 py-1.5 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[#4B606B]">High total est. (₹, optional)</label>
              <input
                type="number"
                step="0.5"
                min="0"
                placeholder="e.g. 60"
                value={upperCost}
                onChange={(e) => setUpperCost(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[#DCE5EA] bg-white px-2.5 py-1.5 text-sm tabular-nums"
              />
            </div>
          </div>

          {error && <p className="text-xs text-red-700">{error}</p>}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-[#DCE5EA] px-3.5 py-2 text-sm font-medium text-[#4B606B]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-[#00685D] px-4 py-2 text-sm font-semibold text-white hover:bg-[#005249]"
            >
              {saving ? "Saving..." : "Save cost & recalculate"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
