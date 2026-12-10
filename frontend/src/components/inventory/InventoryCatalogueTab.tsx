import React from "react";
import { MedicineItem } from "../../types";

export const InventoryCatalogueTab: React.FC<{ medicines: MedicineItem[] }> = ({ medicines }) => (
  <div id="panel-catalogue" role="tabpanel" aria-labelledby="tab-catalogue" className="card-panel p-5 overflow-x-auto">
    <table className="w-full text-left text-xs">
      <caption className="sr-only">Medicine catalogue with unit cost, storage requirements, and primary suppliers</caption>
      <thead>
        <tr className="border-b border-slate-200 text-slate-600">
          <th scope="col" className="py-2">SKU</th>
          <th scope="col" className="py-2">Medicine Name</th>
          <th scope="col" className="py-2">Category</th>
          <th scope="col" className="py-2">Unit Cost</th>
          <th scope="col" className="py-2">Storage</th>
          <th scope="col" className="py-2">MOQ</th>
          <th scope="col" className="py-2">Primary Supplier</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {medicines.map((m) => (
          <tr key={m.id}>
            <td className="py-2 font-mono">{m.sku}</td>
            <td className="py-2 font-medium text-navy-900">
              {m.name}{" "}
              {m.is_critical && (
                <span className="ml-1 text-[10px] px-1.5 py-0.5 rounded bg-rose-50 text-rose-800">Critical</span>
              )}
            </td>
            <td className="py-2">{m.category}</td>
            <td className="py-2">${m.unit_cost.toFixed(2)}</td>
            <td className="py-2">{m.storage_temp}</td>
            <td className="py-2">{m.min_order_qty}</td>
            <td className="py-2">
              {m.supplier_name} ({m.supplier_lead_time_days}d lead)
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);
