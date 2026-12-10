import React, { useEffect, useState } from "react";
import { CheckCircle2, ShoppingCart } from "lucide-react";
import { api, extractApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { ProcurementItem, PurchaseOrderItem } from "../types";
import { RiskBadge } from "../components/RiskBadge";

export const ProcurementPage: React.FC = () => {
  const { user } = useAuth();
  const [tab, setTab] = useState<"recs" | "pos">("recs");
  const [recs, setRecs] = useState<ProcurementItem[]>([]);
  const [pos, setPos] = useState<PurchaseOrderItem[]>([]);
  const [totalCost, setTotalCost] = useState(0);
  const [msg, setMsg] = useState<string | null>(null);

  const loadAll = async () => {
    const [r1, r2] = await Promise.all([
      api.get("/api/procurement/recommendations"),
      api.get("/api/procurement/purchase-orders"),
    ]);
    setRecs(r1.data.recommendations);
    setTotalCost(r1.data.total_estimated_cost);
    setPos(r2.data.purchase_orders);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const approvePO = async (id: number) => {
    setMsg(null);
    try {
      const res = await api.post(`/api/procurement/${id}/approve`);
      setMsg(`Purchase Order ${res.data.po_number} issued (ETA ${res.data.expected_delivery_date}).`);
      await loadAll();
    } catch (err: unknown) {
      setMsg(extractApiError(err, "Failed to approve procurement recommendation."));
    }
  };

  const canApprove = user?.permissions?.approve_procurement;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Intelligent Procurement Center</h1>
          <p className="text-sm text-slate-500">
            Net replenishment calculation: Forecast Demand + Safety Stock − Usable Stock − Confirmed Incoming, rounded to MOQ.
          </p>
        </div>
        <div className="card-panel px-4 py-2 text-xs">
          <span className="text-slate-500">Estimated Total PO Spend:</span>{" "}
          <span className="font-bold text-navy-900 text-sm">${totalCost.toLocaleString()}</span>
        </div>
      </div>

      {msg && (
        <div role="status" aria-live="polite" className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-medium">
          {msg}
        </div>
      )}

      <div role="tablist" aria-label="Procurement sections" className="flex gap-2 border-b border-slate-200">
        <button
          id="tab-recs"
          type="button"
          role="tab"
          aria-selected={tab === "recs"}
          aria-controls="panel-recs"
          onClick={() => setTab("recs")}
          className={`px-4 py-2 text-xs font-semibold border-b-2 ${
            tab === "recs" ? "border-teal-600 text-teal-800" : "border-transparent text-slate-600"
          }`}
        >
          AI Purchase Recommendations ({recs.length})
        </button>
        <button
          id="tab-pos"
          type="button"
          role="tab"
          aria-selected={tab === "pos"}
          aria-controls="panel-pos"
          onClick={() => setTab("pos")}
          className={`px-4 py-2 text-xs font-semibold border-b-2 ${
            tab === "pos" ? "border-teal-600 text-teal-800" : "border-transparent text-slate-600"
          }`}
        >
          Active Purchase Orders ({pos.length})
        </button>
      </div>

      {tab === "recs" && (
        <div id="panel-recs" role="tabpanel" aria-labelledby="tab-recs" className="card-panel p-5 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <caption className="sr-only">AI-generated net replenishment procurement recommendations</caption>
            <thead>
              <tr className="border-b border-slate-200 text-slate-600">
                <th scope="col" className="py-2 pr-2">Facility</th>
                <th scope="col" className="py-2 pr-2">Medicine</th>
                <th scope="col" className="py-2 pr-2">Supplier (Lead)</th>
                <th scope="col" className="py-2 pr-2">Usable / Incoming</th>
                <th scope="col" className="py-2 pr-2">Rec Qty</th>
                <th scope="col" className="py-2 pr-2">Est. Cost</th>
                <th scope="col" className="py-2 pr-2">Priority</th>
                <th scope="col" className="py-2 pr-2">Status</th>
                <th scope="col" className="py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {recs.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50">
                  <td className="py-2.5 pr-2 font-medium text-navy-900">{r.facility_name}</td>
                  <td className="py-2.5 pr-2">
                    <div className="font-medium">{r.medicine_name}</div>
                    <div className="text-[11px] text-slate-600">Order by {r.suggested_order_date}</div>
                  </td>
                  <td className="py-2.5 pr-2">
                    {r.supplier_name} ({r.supplier_lead_time_days}d)
                  </td>
                  <td className="py-2.5 pr-2">
                    {r.usable_inventory} / {r.confirmed_incoming}
                  </td>
                  <td className="py-2.5 pr-2 font-bold">{r.recommended_qty}</td>
                  <td className="py-2.5 pr-2">${r.estimated_cost.toLocaleString()}</td>
                  <td className="py-2.5 pr-2">
                    <RiskBadge level={r.priority} />
                  </td>
                  <td className="py-2.5 pr-2">
                    <RiskBadge level={r.status} />
                  </td>
                  <td className="py-2.5 text-right">
                    {r.status === "recommended" && canApprove ? (
                      <button
                        type="button"
                        onClick={() => approvePO(r.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-navy-900 hover:bg-navy-800 text-white font-semibold"
                      >
                        <ShoppingCart className="w-3.5 h-3.5" /> Issue PO
                      </button>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-emerald-700 font-semibold">
                        <CheckCircle2 className="w-3.5 h-3.5" /> {r.status}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "pos" && (
        <div id="panel-pos" role="tabpanel" aria-labelledby="tab-pos" className="card-panel p-5 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <caption className="sr-only">Issued purchase orders and expected delivery dates</caption>
            <thead>
              <tr className="border-b border-slate-200 text-slate-600">
                <th scope="col" className="py-2">PO Number</th>
                <th scope="col" className="py-2">Facility</th>
                <th scope="col" className="py-2">Medicine</th>
                <th scope="col" className="py-2">Supplier</th>
                <th scope="col" className="py-2">Qty</th>
                <th scope="col" className="py-2">Total Cost</th>
                <th scope="col" className="py-2">Order Date</th>
                <th scope="col" className="py-2">Expected Delivery</th>
                <th scope="col" className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {pos.map((po) => (
                <tr key={po.id}>
                  <td className="py-2 font-mono font-semibold text-navy-900">{po.po_number}</td>
                  <td className="py-2">{po.facility_name}</td>
                  <td className="py-2">{po.medicine_name}</td>
                  <td className="py-2">{po.supplier_name}</td>
                  <td className="py-2 font-semibold">{po.quantity_ordered}</td>
                  <td className="py-2">${po.total_cost.toLocaleString()}</td>
                  <td className="py-2">{po.order_date}</td>
                  <td className="py-2">{po.expected_delivery_date}</td>
                  <td className="py-2 capitalize">{po.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
