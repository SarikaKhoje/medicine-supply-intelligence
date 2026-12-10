import React from "react";
import { StockMovementItem } from "../../types";

export const InventoryMovementsTab: React.FC<{ movements: StockMovementItem[] }> = ({ movements }) => (
  <div id="panel-movements" role="tabpanel" aria-labelledby="tab-movements" className="card-panel p-5 overflow-x-auto">
    <table className="w-full text-left text-xs">
      <caption className="sr-only">Audit log of medicine stock receipts, transfers, and adjustments</caption>
      <thead>
        <tr className="border-b border-slate-200 text-slate-600">
          <th scope="col" className="py-2">Timestamp</th>
          <th scope="col" className="py-2">Facility</th>
          <th scope="col" className="py-2">Medicine</th>
          <th scope="col" className="py-2">Type</th>
          <th scope="col" className="py-2">Delta</th>
          <th scope="col" className="py-2">Reference</th>
          <th scope="col" className="py-2">Notes</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {movements.map((mv) => (
          <tr key={mv.id}>
            <td className="py-2 text-slate-600">{new Date(mv.created_at).toLocaleString()}</td>
            <td className="py-2 font-medium">{mv.facility_name}</td>
            <td className="py-2">{mv.medicine_name}</td>
            <td className="py-2 capitalize">{mv.movement_type.replace("_", " ")}</td>
            <td className={`py-2 font-semibold ${mv.quantity_delta >= 0 ? "text-emerald-700" : "text-rose-700"}`}>
              {mv.quantity_delta >= 0 ? `+${mv.quantity_delta}` : mv.quantity_delta}
            </td>
            <td className="py-2 font-mono text-[11px]">{mv.reference_id}</td>
            <td className="py-2 text-slate-600">{mv.notes}</td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);
