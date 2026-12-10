import React, { useEffect, useState } from "react";
import { ArrowLeftRight, Check, Play, X } from "lucide-react";
import { api, extractApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { RedistributionItem } from "../types";
import { RiskBadge } from "../components/RiskBadge";

export const RedistributionPage: React.FC = () => {
  const { user } = useAuth();
  const [items, setItems] = useState<RedistributionItem[]>([]);
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [optimizing, setOptimizing] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);

  const loadData = async () => {
    const res = await api.get("/api/redistribution/recommendations");
    setItems(res.data.recommendations);
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleOptimize = async () => {
    setOptimizing(true);
    setBanner(null);
    try {
      const res = await api.post("/api/redistribution/optimize", { horizon_days: 14, transport_disruption_pct: 0 });
      setBanner(
        `MILP Optimizer (${res.data.solver_status}) generated ${res.data.recommendations.length} feasible transfers (${res.data.total_units_redistributed} units, ${res.data.total_expiry_saved_units} expiry units rescued).`
      );
      await loadData();
    } finally {
      setOptimizing(false);
    }
  };

  const handleDecision = async (id: number, action: "approve" | "reject") => {
    setBanner(null);
    try {
      await api.post(`/api/redistribution/${id}/${action}`, {
        decision_notes: action === "approve" ? "Approved by authorized hospital logistics reviewer" : "Declined during clinical review",
      });
      setBanner(`Transfer proposal #${id} ${action === "approve" ? "approved and inventory updated" : "rejected"}.`);
      await loadData();
    } catch (err: unknown) {
      setBanner(extractApiError(err, `Failed to ${action} transfer.`));
    }
  };

  const visible = filterStatus === "all" ? items : items.filter((i) => i.status === filterStatus);
  const canApprove = user?.permissions?.approve_transfers;
  const canOptimize = user?.permissions?.manage_inventory;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Smart Redistribution Center (MILP Optimizer)</h1>
          <p className="text-sm text-slate-500">
            Constrained HiGHS linear-integer optimization matching surplus/near-expiry batches to predicted shortages. Human approval required.
          </p>
        </div>
        {canOptimize && (
          <button
            type="button"
            onClick={handleOptimize}
            disabled={optimizing}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-60"
          >
            <Play className="w-4 h-4" /> {optimizing ? "Running MILP Solver..." : "Run Optimization Engine"}
          </button>
        )}
      </div>

      {banner && (
        <div role="status" aria-live="polite" className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-teal-900 text-xs font-medium">
          {banner}
        </div>
      )}

      <div role="tablist" aria-label="Filter transfer status" className="flex gap-2">
        {["all", "proposed", "approved", "rejected"].map((st) => (
          <button
            key={st}
            type="button"
            role="tab"
            aria-selected={filterStatus === st}
            onClick={() => setFilterStatus(st)}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold capitalize border ${
              filterStatus === st ? "bg-navy-900 text-white border-navy-900" : "bg-white text-slate-600 border-slate-200"
            }`}
          >
            {st}
          </button>
        ))}
      </div>

      <div className="space-y-4">
        {visible.map((r) => (
          <div key={r.id} className="card-panel p-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div className="space-y-2 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <ArrowLeftRight className="w-4 h-4 text-teal-600" />
                <span className="font-bold text-sm text-navy-900">
                  {r.medicine_name} ({r.recommended_qty} units)
                </span>
                <RiskBadge level={r.status || "proposed"} />
                {r.estimated_expiry_saved_qty > 0 && (
                  <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-semibold">
                    Rescues {r.estimated_expiry_saved_qty} near-expiry units
                  </span>
                )}
              </div>

              <div className="text-xs text-slate-700 font-medium">
                {r.source_facility_name} → {r.destination_facility_name} • Batch{" "}
                <span className="font-mono">{r.batch_number}</span> (Expires {r.batch_expiry_date}) • ETA {r.expected_arrival_hours}h
              </div>

              <p className="text-xs text-slate-600">{r.explanation_text}</p>

              <div className="flex flex-wrap gap-4 text-[11px] text-slate-500 pt-1">
                <span>Transport Cost: ${r.transport_cost.toFixed(2)}</span>
                <span>Shortage Reduction: {r.estimated_shortage_reduction} units</span>
                <span className="font-semibold text-emerald-700">Net Counterfactual Benefit: +${r.net_benefit_score.toFixed(2)}</span>
              </div>
            </div>

            {r.status === "proposed" && canApprove && r.id && (
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => handleDecision(r.id!, "approve")}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                >
                  <Check className="w-4 h-4" aria-hidden="true" /> Approve
                </button>
                <button
                  type="button"
                  onClick={() => handleDecision(r.id!, "reject")}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 hover:bg-slate-100 text-slate-700 text-xs font-semibold"
                >
                  <X className="w-4 h-4" aria-hidden="true" /> Reject
                </button>
              </div>
            )}
          </div>
        ))}
        {visible.length === 0 && (
          <div className="card-panel p-8 text-center text-sm text-slate-500">
            No redistribution proposals match the current filter.
          </div>
        )}
      </div>
    </div>
  );
};
