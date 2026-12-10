import React, { useEffect, useState } from "react";
import { FlaskConical, Play } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";

export const SimulatorPage: React.FC = () => {
  const [name, setName] = useState("Monsoon Demand Surge + Supplier Delay");
  const [demandMult, setDemandMult] = useState(1.3);
  const [delayDays, setDelayDays] = useState(5);
  const [depletionPct, setDepletionPct] = useState(10);
  const [transportPct, setTransportPct] = useState(20);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<any | null>(null);
  const [history, setHistory] = useState<any[]>([]);

  const loadHistory = async () => {
    const res = await api.get("/api/simulations/history");
    setHistory(res.data.simulations);
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const runSim = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunning(true);
    try {
      const res = await api.post("/api/simulations/run", {
        name,
        demand_multiplier: demandMult,
        supplier_delay_days: delayDays,
        stock_depletion_pct: depletionPct,
        transport_disruption_pct: transportPct,
      });
      setResult(res.data);
      await loadHistory();
    } finally {
      setRunning(false);
    }
  };

  const chartData = result
    ? [
        {
          metric: "Critical Alerts",
          Baseline: result.baseline.critical_risk_count,
          Simulated: result.simulated.critical_risk_count,
        },
        {
          metric: "High Risk Alerts",
          Baseline: result.baseline.high_risk_count,
          Simulated: result.simulated.high_risk_count,
        },
        {
          metric: "Redistributed Units",
          Baseline: result.baseline.redistribution_units,
          Simulated: result.simulated.redistribution_units,
        },
        {
          metric: "Resilience Score",
          Baseline: result.baseline.resilience_score,
          Simulated: result.simulated.resilience_score,
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">What-If Crisis Simulator & Counterfactual Intelligence</h1>
        <p className="text-sm text-slate-500">
          Recalculates ML demand forecasts, stockout classifications, MILP redistribution, and procurement under supply-chain disruptions.
        </p>
      </div>

      <form onSubmit={runSim} className="card-panel p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-bold text-navy-900">
            <FlaskConical className="w-4 h-4 text-teal-600" />
            Configure Disruption Parameters
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <button
              type="button"
              onClick={() => {
                setName("+30% Demand Spike");
                setDemandMult(1.3);
                setDelayDays(0);
                setDepletionPct(0);
                setTransportPct(0);
              }}
              className="px-2.5 py-1 rounded border hover:bg-slate-50"
            >
              +30% Demand
            </button>
            <button
              type="button"
              onClick={() => {
                setName("+50% Outbreak Surge");
                setDemandMult(1.5);
                setDelayDays(4);
                setDepletionPct(10);
                setTransportPct(15);
              }}
              className="px-2.5 py-1 rounded border hover:bg-slate-50"
            >
              +50% Surge + 4d Delay
            </button>
            <button
              type="button"
              onClick={() => {
                setName("+100% Mass Casualty Crisis");
                setDemandMult(2.0);
                setDelayDays(7);
                setDepletionPct(25);
                setTransportPct(40);
              }}
              className="px-2.5 py-1 rounded border hover:bg-slate-50 text-rose-700 border-rose-200"
            >
              +100% Severe Crisis
            </button>
          </div>
        </div>

        <div className="grid md:grid-cols-5 gap-4 text-xs">
          <div className="md:col-span-2">
            <label htmlFor="sim-name" className="font-semibold text-slate-700">Scenario Name</label>
            <input
              id="sim-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 w-full px-3 py-2 border rounded-lg"
            />
          </div>
          <div>
            <label htmlFor="sim-demand" className="font-semibold text-slate-700">
              Demand Multiplier ({demandMult.toFixed(2)}x)
            </label>
            <input
              id="sim-demand"
              type="range"
              min="1.0"
              max="2.2"
              step="0.1"
              aria-valuetext={`${demandMult.toFixed(2)}x demand`}
              value={demandMult}
              onChange={(e) => setDemandMult(Number(e.target.value))}
              className="mt-2 w-full"
            />
          </div>
          <div>
            <label htmlFor="sim-delay" className="font-semibold text-slate-700">
              Supplier Delay (+{delayDays} days)
            </label>
            <input
              id="sim-delay"
              type="range"
              min="0"
              max="14"
              step="1"
              aria-valuetext={`${delayDays} days supplier delay`}
              value={delayDays}
              onChange={(e) => setDelayDays(Number(e.target.value))}
              className="mt-2 w-full"
            />
          </div>
          <div>
            <label htmlFor="sim-depletion" className="font-semibold text-slate-700">
              Stock Depletion ({depletionPct}%)
            </label>
            <input
              id="sim-depletion"
              type="range"
              min="0"
              max="50"
              step="5"
              aria-valuetext={`${depletionPct}% stock depletion`}
              value={depletionPct}
              onChange={(e) => setDepletionPct(Number(e.target.value))}
              className="mt-2 w-full"
            />
          </div>
        </div>

        <div className="flex items-center justify-between pt-2">
          <div className="text-xs text-slate-600">
            <label htmlFor="sim-transport">
              Transport Disruption: <span className="font-semibold text-navy-900">{transportPct}%</span> capacity reduction
            </label>
            <input
              id="sim-transport"
              type="range"
              min="0"
              max="60"
              step="10"
              aria-valuetext={`${transportPct}% transport disruption`}
              value={transportPct}
              onChange={(e) => setTransportPct(Number(e.target.value))}
              className="ml-3 align-middle"
            />
          </div>
          <button
            type="submit"
            disabled={running}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-xs font-semibold disabled:opacity-60"
          >
            <Play className="w-4 h-4" /> {running ? "Recalculating ML & MILP..." : "Execute Simulation"}
          </button>
        </div>
      </form>

      {result && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="card-panel p-4">
              <div className="text-xs text-slate-500">Shortage Units Delta (14d)</div>
              <div className="text-2xl font-bold text-rose-600 mt-1">
                {result.delta.shortage_units_delta >= 0 ? `+${result.delta.shortage_units_delta}` : result.delta.shortage_units_delta}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                {result.baseline.total_shortage_units} → {result.simulated.total_shortage_units} units
              </div>
            </div>
            <div className="card-panel p-4">
              <div className="text-xs text-slate-500">Critical Risk Delta</div>
              <div className="text-2xl font-bold text-amber-600 mt-1">
                {result.delta.critical_risk_delta >= 0 ? `+${result.delta.critical_risk_delta}` : result.delta.critical_risk_delta}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                {result.baseline.critical_risk_count} → {result.simulated.critical_risk_count} lines
              </div>
            </div>
            <div className="card-panel p-4">
              <div className="text-xs text-slate-500">Additional Procurement Spend</div>
              <div className="text-2xl font-bold text-navy-900 mt-1">
                +${result.delta.procurement_cost_delta.toLocaleString()}
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                Total needed: ${result.simulated.procurement_estimated_cost.toLocaleString()}
              </div>
            </div>
            <div className="card-panel p-4">
              <div className="text-xs text-slate-500">Resilience Score Impact</div>
              <div className="text-2xl font-bold text-teal-700 mt-1">
                {result.delta.resilience_score_delta} pts
              </div>
              <div className="text-[11px] text-slate-500 mt-1">
                {result.baseline.resilience_score} → {result.simulated.resilience_score} / 100
              </div>
            </div>
          </div>

          <div className="grid lg:grid-cols-2 gap-6">
            <div className="card-panel p-5">
              <h3 className="text-sm font-bold text-navy-900 mb-4">Original vs Crisis Scenario Comparison</h3>
              <div role="img" aria-label="Grouped bar chart comparing baseline vs crisis scenario alerts, transfers, and resilience score" className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="metric" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="Baseline" fill="#0B1F3A" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Simulated" fill="#0D9488" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card-panel p-5 space-y-4">
              <h3 className="text-sm font-bold text-navy-900">Counterfactual Decision Intelligence</h3>
              <p className="text-xs text-slate-500">{result.counterfactual.impact_basis}</p>
              <div className="grid grid-cols-2 gap-4 text-xs">
                <div className="p-4 rounded-xl bg-rose-50 border border-rose-200">
                  <div className="font-bold text-rose-800 mb-2">Without AI Intervention</div>
                  <div>Projected Shortage: {result.counterfactual.without_intervention.projected_shortage_units} units</div>
                  <div>Critical Facilities Exposed: {result.counterfactual.without_intervention.critical_facilities_exposed}</div>
                  <div>Projected Wastage: {result.counterfactual.without_intervention.projected_wastage_units} units</div>
                </div>
                <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200">
                  <div className="font-bold text-emerald-800 mb-2">With MILP Redistribution</div>
                  <div>Remaining Shortage: {result.counterfactual.with_ai_intervention.projected_shortage_units} units</div>
                  <div>Shortage Reduced: {result.counterfactual.with_ai_intervention.shortage_reduction_units} units</div>
                  <div>Net Financial Benefit: ${result.counterfactual.with_ai_intervention.estimated_net_financial_impact_usd.toLocaleString()}</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {history.length > 0 && (
        <div className="card-panel p-5">
          <h3 className="text-sm font-bold text-navy-900 mb-3">Recent Simulation Runs</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <caption className="sr-only">History of executed crisis simulation scenarios</caption>
              <thead>
                <tr className="border-b border-slate-200 text-slate-600">
                  <th scope="col" className="py-2">Scenario</th>
                  <th scope="col" className="py-2">Demand</th>
                  <th scope="col" className="py-2">Delay</th>
                  <th scope="col" className="py-2">Resilience Shift</th>
                  <th scope="col" className="py-2">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {history.slice(0, 8).map((h) => (
                  <tr key={h.id}>
                    <td className="py-2 font-medium text-navy-900">{h.name}</td>
                    <td className="py-2">{h.demand_multiplier}x</td>
                    <td className="py-2">+{h.supplier_delay_days}d</td>
                    <td className="py-2">
                      {h.baseline?.resilience_score} → {h.simulated?.resilience_score}
                    </td>
                    <td className="py-2 text-slate-500">{new Date(h.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
