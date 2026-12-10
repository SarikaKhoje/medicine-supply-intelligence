import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeftRight,
  Building2,
  CalendarClock,
  CheckCircle2,
  Package,
  Pill,
  Shield,
  ShoppingCart,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import { DashboardResponse, StockoutPrediction } from "../types";
import { RiskBadge } from "../components/RiskBadge";
import { ShapModal } from "../components/ShapModal";

const RISK_COLORS: Record<string, string> = {
  Critical: "#e11d48",
  High: "#d97706",
  Medium: "#0284c7",
  Low: "#059669",
};

export const DashboardPage: React.FC = () => {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedPred, setSelectedPred] = useState<StockoutPrediction | null>(null);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await api.get<DashboardResponse>("/api/reports/dashboard");
        setData(res.data);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  if (loading || !data) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-64 bg-slate-200 rounded animate-pulse" />
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-28 bg-white rounded-xl border border-slate-200 animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  const { kpis, resilience } = data;

  const kpiCards = [
    { label: "Monitored Facilities", value: kpis.total_facilities, icon: Building2, tone: "text-navy-900 bg-slate-100" },
    { label: "Essential Medicines", value: kpis.total_medicines, icon: Pill, tone: "text-teal-700 bg-teal-50" },
    { label: "Total Usable Stock", value: kpis.total_stock.toLocaleString(), icon: Package, tone: "text-sky-700 bg-sky-50" },
    { label: "Critical Shortage Alerts", value: kpis.critical_shortage_alerts, icon: AlertTriangle, tone: "text-rose-700 bg-rose-50" },
    { label: "High-Risk Lines", value: kpis.high_risk_medicines, icon: TrendingUp, tone: "text-amber-700 bg-amber-50" },
    { label: "Near-Expiry Batches", value: kpis.near_expiry_batches, icon: CalendarClock, tone: "text-amber-700 bg-amber-50" },
    { label: "Surplus Stock Lines", value: kpis.surplus_inventory_lines, icon: CheckCircle2, tone: "text-emerald-700 bg-emerald-50" },
    { label: "Pending Transfers", value: kpis.pending_transfer_proposals, icon: ArrowLeftRight, tone: "text-indigo-700 bg-indigo-50" },
    { label: "Procurement Actions", value: kpis.procurement_recommendations, icon: ShoppingCart, tone: "text-navy-700 bg-slate-100" },
    {
      label: "Resilience Score",
      value: `${kpis.network_resilience_score}/100`,
      sub: kpis.resilience_band,
      icon: Shield,
      tone: "text-teal-700 bg-teal-50",
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Executive Supply Intelligence</h1>
          <p className="text-sm text-slate-500">
            Live telemetry from trained ML models, FEFO expiry monitoring, and MILP redistribution engine.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            to="/redistribution"
            className="px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold transition-colors"
          >
            Review Transfers ({kpis.pending_transfer_proposals})
          </Link>
          <Link
            to="/simulator"
            className="px-3.5 py-2 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-xs font-semibold transition-colors"
          >
            Run Crisis Simulator
          </Link>
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
        {kpiCards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="card-panel p-4 flex flex-col justify-between">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">{c.label}</span>
                <div className={`p-2 rounded-lg ${c.tone}`}>
                  <Icon className="w-4 h-4" />
                </div>
              </div>
              <div className="mt-3 flex items-baseline justify-between">
                <span className="text-2xl font-bold text-navy-900">{c.value}</span>
                {c.sub && <span className="text-xs font-semibold text-teal-700">{c.sub}</span>}
              </div>
            </div>
          );
        })}
      </div>

      {/* Resilience Breakdown + Charts */}
      <div className="grid lg:grid-cols-3 gap-6">
        <div className="card-panel p-5 lg:col-span-1">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-navy-900">Network Resilience Decomposition</h2>
            <span className="text-sm font-bold text-teal-700">{resilience.overall_score} / 100</span>
          </div>
          <div className="space-y-3">
            {resilience.components.map((comp) => (
              <div key={comp.key}>
                <div className="flex justify-between text-xs mb-1">
                  <span className="font-medium text-slate-700">
                    {comp.factor} ({Math.round(comp.weight * 100)}%)
                  </span>
                  <span className="font-semibold text-navy-900">{comp.score}%</span>
                </div>
                <div
                  role="progressbar"
                  aria-label={`${comp.factor} score`}
                  aria-valuenow={Math.round(comp.score)}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  className="h-2 bg-slate-100 rounded-full overflow-hidden"
                >
                  <div className="h-full bg-teal-600 rounded-full" style={{ width: `${comp.score}%` }} />
                </div>
                <p className="text-[11px] text-slate-500 mt-0.5">{comp.detail}</p>
              </div>
            ))}
          </div>
          <p className="mt-4 text-[11px] text-slate-400 border-t border-slate-100 pt-2">
            {resilience.methodology_note}
          </p>
        </div>

        <div className="card-panel p-5">
          <h2 className="text-sm font-semibold text-navy-900 mb-4">Stockout Risk Distribution</h2>
          <div role="img" aria-label="Bar chart showing counts of Critical, High, Medium, and Low stockout risk lines" className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.risk_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                  {data.risk_distribution.map((entry) => (
                    <Cell key={entry.name} fill={RISK_COLORS[entry.name] || "#0D9488"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card-panel p-5">
          <h2 className="text-sm font-semibold text-navy-900 mb-4">Usable Inventory by Therapeutic Category</h2>
          <div role="img" aria-label="Horizontal bar chart showing usable stock units by therapeutic category" className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.category_stock} layout="vertical" margin={{ left: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fontSize: 11 }} />
                <YAxis dataKey="category" type="category" width={95} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="units" fill="#0B1F3A" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Top Alerts + Redistribution Table */}
      <div className="grid lg:grid-cols-2 gap-6">
        <div className="card-panel p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-navy-900">Priority Stockout Alerts (Click for SHAP)</h2>
            <Link to="/predictions" className="text-xs font-semibold text-teal-700 hover:underline">
              View All
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <caption className="sr-only">Priority medicine stockout alerts across facilities</caption>
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th scope="col" className="py-2 pr-2">Facility</th>
                  <th scope="col" className="py-2 pr-2">Medicine</th>
                  <th scope="col" className="py-2 pr-2">Stock</th>
                  <th scope="col" className="py-2 pr-2">Cover</th>
                  <th scope="col" className="py-2 pr-2">Risk</th>
                  <th scope="col" className="py-2 text-right">Explain</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.top_stockout_alerts.map((p) => (
                  <tr key={`${p.facility_id}-${p.medicine_id}`} className="hover:bg-slate-50">
                    <td className="py-2.5 pr-2 font-medium text-navy-900">{p.facility_code}</td>
                    <td className="py-2.5 pr-2">{p.medicine_name}</td>
                    <td className="py-2.5 pr-2">{p.current_stock}</td>
                    <td className="py-2.5 pr-2">{p.days_to_stockout}d</td>
                    <td className="py-2.5 pr-2">
                      <RiskBadge level={p.risk_category} />
                    </td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedPred(p)}
                        aria-label={`Inspect SHAP explanation for ${p.medicine_name} at ${p.facility_name}`}
                        className="px-2 py-1 rounded bg-teal-50 text-teal-800 hover:bg-teal-100 font-semibold"
                      >
                        SHAP
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card-panel p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-navy-900">Top MILP Redistribution Proposals</h2>
            <Link to="/redistribution" className="text-xs font-semibold text-teal-700 hover:underline">
              Manage Approvals
            </Link>
          </div>
          <div className="space-y-3">
            {data.top_redistribution_proposals.map((r, idx) => (
              <div key={idx} className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                <div className="flex items-center justify-between font-semibold text-navy-900">
                  <span>
                    {r.medicine_name} ({r.recommended_qty} units)
                  </span>
                  <span className="text-emerald-700">+${r.net_benefit_score.toFixed(0)} net value</span>
                </div>
                <div className="text-slate-600 mt-1">
                  {r.source_facility_name} → {r.destination_facility_name} • Batch {r.batch_number} (
                  {r.batch_remaining_days}d shelf life)
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <ShapModal prediction={selectedPred} onClose={() => setSelectedPred(null)} />
    </div>
  );
};
