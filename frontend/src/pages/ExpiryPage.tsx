import React, { useEffect, useState } from "react";
import { CalendarClock } from "lucide-react";
import { api } from "../api/client";
import { ExpiryBatchItem } from "../types";
import { RiskBadge } from "../components/RiskBadge";

export const ExpiryPage: React.FC = () => {
  const [summary, setSummary] = useState<any>(null);
  const [batches, setBatches] = useState<ExpiryBatchItem[]>([]);

  useEffect(() => {
    api.get("/api/ai/expiry-risks").then((res) => {
      setSummary(res.data.summary);
      setBatches(res.data.batches);
    });
  }, []);

  if (!summary) return <div className="text-sm text-slate-500">Loading FEFO expiry analytics...</div>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Medicine Expiry Intelligence & FEFO</h1>
        <p className="text-sm text-slate-500">
          Batch-level expiry horizons (7/15/30 days), projected wastage calculations, and First-Expiry-First-Out dispatch priorities.
        </p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="card-panel p-4">
          <div className="text-xs text-slate-500">Expiring &lt;= 7 Days</div>
          <div className="text-2xl font-bold text-rose-600 mt-2">{summary.within_7_days}</div>
        </div>
        <div className="card-panel p-4">
          <div className="text-xs text-slate-500">Expiring &lt;= 15 Days</div>
          <div className="text-2xl font-bold text-amber-600 mt-2">{summary.within_15_days}</div>
        </div>
        <div className="card-panel p-4">
          <div className="text-xs text-slate-500">Expiring &lt;= 30 Days</div>
          <div className="text-2xl font-bold text-sky-600 mt-2">{summary.within_30_days}</div>
        </div>
        <div className="card-panel p-4">
          <div className="text-xs text-slate-500">Projected Wastage Units</div>
          <div className="text-2xl font-bold text-navy-900 mt-2">{summary.total_expected_wastage_units}</div>
        </div>
        <div className="card-panel p-4">
          <div className="text-xs text-slate-500">Value at Wastage Risk</div>
          <div className="text-2xl font-bold text-rose-700 mt-2">${summary.total_expected_wastage_value.toLocaleString()}</div>
        </div>
      </div>

      <div className="card-panel p-5">
        <div className="flex items-center gap-2 mb-4">
          <CalendarClock className="w-4 h-4 text-teal-600" />
          <h2 className="text-sm font-bold text-navy-900">FEFO At-Risk Batch Monitoring</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <caption className="sr-only">FEFO batch expiry monitoring and expected wastage values</caption>
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th scope="col" className="py-2 pr-2">Facility</th>
                <th scope="col" className="py-2 pr-2">Medicine</th>
                <th scope="col" className="py-2 pr-2">Batch #</th>
                <th scope="col" className="py-2 pr-2">Stock</th>
                <th scope="col" className="py-2 pr-2">Remaining</th>
                <th scope="col" className="py-2 pr-2">Unconsumed Risk</th>
                <th scope="col" className="py-2 pr-2">Wastage Value</th>
                <th scope="col" className="py-2">FEFO Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {batches.map((b) => (
                <tr key={b.batch_id} className="hover:bg-slate-50">
                  <td className="py-2.5 pr-2 font-medium text-navy-900">{b.facility_name}</td>
                  <td className="py-2.5 pr-2">{b.medicine_name}</td>
                  <td className="py-2.5 pr-2 font-mono text-[11px]">{b.batch_number}</td>
                  <td className="py-2.5 pr-2">{b.quantity_on_hand}</td>
                  <td className="py-2.5 pr-2">
                    <RiskBadge level={b.expiry_bucket} /> <span className="ml-1 text-slate-500">({b.remaining_days}d)</span>
                  </td>
                  <td className="py-2.5 pr-2 font-semibold text-rose-700">{b.expected_wastage_units}</td>
                  <td className="py-2.5 pr-2">${b.expected_wastage_value.toFixed(2)}</td>
                  <td className="py-2.5 text-slate-600 max-w-xs">{b.fefo_recommendation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
