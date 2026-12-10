import React from "react";
import { Search } from "lucide-react";
import { InventoryBatchItem } from "../../types";
import { RiskBadge } from "../RiskBadge";

interface Props {
  items: InventoryBatchItem[];
  search: string;
  setSearch: (v: string) => void;
  category: string;
  setCategory: (v: string) => void;
  page: number;
  totalPages: number;
  onSearch: (e: React.FormEvent) => void;
  onPageChange: (nextPage: number) => void;
}

export const InventoryBatchesTab: React.FC<Props> = ({
  items,
  search,
  setSearch,
  category,
  setCategory,
  page,
  totalPages,
  onSearch,
  onPageChange,
}) => (
  <div id="panel-batches" role="tabpanel" aria-labelledby="tab-batches" className="card-panel p-5 space-y-4">
    <form onSubmit={onSearch} className="flex flex-wrap gap-3">
      <div className="relative flex-1 min-w-[220px]">
        <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" aria-hidden="true" />
        <input
          aria-label="Search medicine, SKU, batch, or facility"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search medicine, SKU, batch, or facility..."
          className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg text-xs"
        />
      </div>
      <select
        aria-label="Filter by therapeutic category"
        value={category}
        onChange={(e) => setCategory(e.target.value)}
        className="px-3 py-2 border border-slate-300 rounded-lg text-xs"
      >
        <option value="">All Categories</option>
        <option value="Critical Care">Critical Care</option>
        <option value="Antibiotics">Antibiotics</option>
        <option value="Cardiovascular">Cardiovascular</option>
        <option value="Endocrinology">Endocrinology</option>
        <option value="Emergency">Emergency</option>
        <option value="Respiratory">Respiratory</option>
        <option value="Analgesics">Analgesics</option>
        <option value="Antivirals">Antivirals</option>
      </select>
      <button type="submit" className="px-4 py-2 rounded-lg bg-navy-900 text-white text-xs font-semibold">
        Filter
      </button>
    </form>

    <div className="overflow-x-auto">
      <table className="w-full text-left text-xs">
        <caption className="sr-only">Batch-level medicine inventory across facilities</caption>
        <thead>
          <tr className="border-b border-slate-200 text-slate-600">
            <th scope="col" className="py-2 pr-2">Facility</th>
            <th scope="col" className="py-2 pr-2">Medicine</th>
            <th scope="col" className="py-2 pr-2">Category</th>
            <th scope="col" className="py-2 pr-2">Batch #</th>
            <th scope="col" className="py-2 pr-2">On Hand</th>
            <th scope="col" className="py-2 pr-2">Safety</th>
            <th scope="col" className="py-2 pr-2">Expiry</th>
            <th scope="col" className="py-2">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {items.map((it) => (
            <tr key={it.id} className="hover:bg-slate-50">
              <td className="py-2.5 pr-2 font-medium text-navy-900">{it.facility_name}</td>
              <td className="py-2.5 pr-2">
                <div className="font-medium">{it.medicine_name}</div>
                <div className="text-[11px] text-slate-500">{it.medicine_sku}</div>
              </td>
              <td className="py-2.5 pr-2">{it.category}</td>
              <td className="py-2.5 pr-2 font-mono text-[11px]">{it.batch_number}</td>
              <td className="py-2.5 pr-2 font-semibold">{it.quantity_on_hand}</td>
              <td className="py-2.5 pr-2 text-slate-600">{it.safety_stock}</td>
              <td className="py-2.5 pr-2">
                {it.expiry_date} ({it.remaining_days}d)
              </td>
              <td className="py-2.5">
                <RiskBadge
                  level={
                    it.remaining_days <= 7
                      ? "within_7_days"
                      : it.remaining_days <= 15
                      ? "within_15_days"
                      : it.remaining_days <= 30
                      ? "within_30_days"
                      : "Low"
                  }
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>

    <div className="flex items-center justify-between pt-2 text-xs text-slate-600">
      <span>
        Page {page} of {totalPages}
      </span>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
          className="px-3 py-1 rounded border disabled:opacity-40"
        >
          Previous
        </button>
        <button
          type="button"
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
          className="px-3 py-1 rounded border disabled:opacity-40"
        >
          Next
        </button>
      </div>
    </div>
  </div>
);
