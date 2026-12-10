import React, { useEffect, useState } from "react";
import { RefreshCw, BrainCircuit } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import {
  FacilitySummary,
  ForecastChartRow,
  ForecastDailyPoint,
  ForecastPairSummary,
  HistoricalDemandPoint,
  MedicineItem,
  ModelVersionMetric,
  StockoutPrediction,
} from "../types";
import { RiskBadge } from "../components/RiskBadge";
import { ShapModal } from "../components/ShapModal";

export const PredictionsPage: React.FC = () => {
  const { user } = useAuth();
  const [models, setModels] = useState<ModelVersionMetric[]>([]);
  const [predictions, setPredictions] = useState<StockoutPrediction[]>([]);
  const [facilities, setFacilities] = useState<FacilitySummary[]>([]);
  const [medicines, setMedicines] = useState<MedicineItem[]>([]);
  const [selectedFac, setSelectedFac] = useState<number>(1);
  const [selectedMed, setSelectedMed] = useState<number>(1);
  const [seriesChart, setSeriesChart] = useState<ForecastChartRow[]>([]);
  const [forecastSummary, setForecastSummary] = useState<ForecastPairSummary | null>(null);
  const [selectedShap, setSelectedShap] = useState<StockoutPrediction | null>(null);
  const [training, setTraining] = useState(false);

  const loadAll = async () => {
    const [mRes, pRes, fRes, medRes] = await Promise.all([
      api.get("/api/ai/model-metrics"),
      api.get("/api/ai/stockout-predictions"),
      api.get("/api/facilities"),
      api.get("/api/medicines"),
    ]);
    setModels(mRes.data.models);
    setPredictions(pRes.data.predictions);
    setFacilities(fRes.data.facilities);
    setMedicines(medRes.data.medicines);
    if (fRes.data.facilities.length > 0) {
      setSelectedFac(fRes.data.facilities[0].id);
    }
  };

  const loadPairForecast = async (fid: number, mid: number) => {
    const res = await api.get("/api/ai/demand-forecast", {
      params: { facility_id: fid, medicine_id: mid, include_series: true },
    });
    const hist = (res.data.historical_30d || []).map((h: HistoricalDemandPoint) => ({
      date: h.date.slice(5),
      actual: h.actual_consumed,
      predicted: null,
      lower: null,
      upper: null,
    }));
    const fcItem = res.data.forecasts?.[0] as ForecastPairSummary | undefined;
    setForecastSummary(fcItem || null);
    const future = (fcItem?.daily_forecast || []).map((d: ForecastDailyPoint) => ({
      date: d.date.slice(5),
      actual: null,
      predicted: d.predicted,
      lower: d.lower_bound,
      upper: d.upper_bound,
    }));
    setSeriesChart([...hist, ...future]);
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (selectedFac && selectedMed) {
      loadPairForecast(selectedFac, selectedMed);
    }
  }, [selectedFac, selectedMed]);

  const handleRetrain = async () => {
    setTraining(true);
    try {
      await api.post("/api/ai/train");
      await loadAll();
      await loadPairForecast(selectedFac, selectedMed);
    } finally {
      setTraining(false);
    }
  };

  const demandModel = models.find((m) => m.model_name === "demand_forecasting");
  const stockoutModel = models.find((m) => m.model_name === "stockout_prediction");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">AI Prediction & Model Evaluation Center</h1>
          <p className="text-sm text-slate-500">
            Chronological train/validation/test forecasting, quantile uncertainty intervals, stockout risk, and SHAP explainability.
          </p>
        </div>
        {user?.permissions?.train_models && (
          <button
            type="button"
            onClick={handleRetrain}
            disabled={training}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-xs font-semibold disabled:opacity-60"
          >
            <RefreshCw className={`w-4 h-4 ${training ? "animate-spin" : ""}`} />
            {training ? "Retraining ML Pipeline..." : "Retrain ML Models"}
          </button>
        )}
      </div>

      {/* Model Evaluation Cards */}
      <div className="grid lg:grid-cols-2 gap-6">
        {demandModel && (
          <div className="card-panel p-5">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h2 className="text-sm font-bold text-navy-900">Module A: Demand Forecasting</h2>
                <p className="text-xs text-slate-500">
                  Selected: <span className="font-semibold text-teal-700">{demandModel.algorithm}</span> • {demandModel.version_tag}
                </p>
              </div>
              <span className="text-xs font-semibold px-2.5 py-1 rounded bg-slate-100">
                Test WAPE: {((demandModel.metrics.test_wape ?? 0) * 100).toFixed(2)}%
              </span>
            </div>
            <div className="grid grid-cols-3 gap-3 text-xs mb-3">
              <div className="p-2.5 rounded-lg bg-slate-50">
                <div className="text-slate-500">Test MAE</div>
                <div className="text-base font-bold text-navy-900">{demandModel.metrics.test_mae}</div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50">
                <div className="text-slate-500">Test RMSE</div>
                <div className="text-base font-bold text-navy-900">{demandModel.metrics.test_rmse}</div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50">
                <div className="text-slate-500">Baseline MAE</div>
                <div className="text-base font-bold text-slate-600">{demandModel.metrics.baseline_test_mae}</div>
              </div>
            </div>
            <div className="text-[11px] text-slate-500">
              Chronological split: {demandModel.train_rows.toLocaleString()} train / {demandModel.val_rows.toLocaleString()} val / {demandModel.test_rows.toLocaleString()} test rows.
            </div>
          </div>
        )}

        {stockoutModel && stockoutModel.metrics.test_metrics && (
          <div className="card-panel p-5">
            <div className="flex items-center justify-between mb-3">
              <div>
                <h2 className="text-sm font-bold text-navy-900">Module B: Stockout Risk Classification</h2>
                <p className="text-xs text-slate-500">
                  Selected: <span className="font-semibold text-teal-700">{stockoutModel.algorithm}</span> (thr {stockoutModel.metrics.decision_threshold})
                </p>
              </div>
              <span className="text-xs font-semibold px-2.5 py-1 rounded bg-emerald-50 text-emerald-700">
                ROC-AUC: {stockoutModel.metrics.test_metrics.roc_auc}
              </span>
            </div>
            <div className="grid grid-cols-4 gap-2 text-xs mb-3">
              <div className="p-2.5 rounded-lg bg-slate-50">
                <div className="text-slate-500">Recall</div>
                <div className="text-base font-bold text-navy-900">
                  {(stockoutModel.metrics.test_metrics.recall * 100).toFixed(1)}%
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50">
                <div className="text-slate-500">Precision</div>
                <div className="text-base font-bold text-navy-900">
                  {(stockoutModel.metrics.test_metrics.precision * 100).toFixed(1)}%
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50">
                <div className="text-slate-500">F1 Score</div>
                <div className="text-base font-bold text-navy-900">{stockoutModel.metrics.test_metrics.f1_score}</div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50">
                <div className="text-slate-500">Accuracy</div>
                <div className="text-base font-bold text-navy-900">
                  {(stockoutModel.metrics.test_metrics.accuracy * 100).toFixed(1)}%
                </div>
              </div>
            </div>
            <div className="text-[11px] text-slate-500">
              Confusion Matrix (TN, FP / FN, TP): {JSON.stringify(stockoutModel.metrics.test_metrics.confusion_matrix)} • Positive class rate: {((stockoutModel.metrics.class_imbalance?.positive_stockout_rate ?? 0) * 100).toFixed(2)}%
            </div>
          </div>
        )}
      </div>

      {/* Interactive 30-day Demand Forecast Chart */}
      <div className="card-panel p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-navy-900">30-Day Demand Forecast vs Historical Actuals (80% Prediction Interval)</h2>
            {forecastSummary && (
              <p className="text-xs text-slate-500 mt-0.5">
                7d Forecast: <span className="font-semibold text-navy-900">{forecastSummary.forecast_7d}</span> | 15d:{" "}
                <span className="font-semibold text-navy-900">{forecastSummary.forecast_15d}</span> | 30d:{" "}
                <span className="font-semibold text-navy-900">{forecastSummary.forecast_30d}</span> (Range: {forecastSummary.lower_30d} – {forecastSummary.upper_30d})
              </p>
            )}
          </div>
          <div className="flex gap-2">
            <select
              aria-label="Filter forecast by facility"
              value={selectedFac}
              onChange={(e) => setSelectedFac(Number(e.target.value))}
              className="px-3 py-1.5 border border-slate-300 rounded-lg text-xs"
            >
              {facilities.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
            </select>
            <select
              aria-label="Filter forecast by medicine"
              value={selectedMed}
              onChange={(e) => setSelectedMed(Number(e.target.value))}
              className="px-3 py-1.5 border border-slate-300 rounded-lg text-xs"
            >
              {medicines.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div role="img" aria-label="Area chart comparing 30-day historical actual consumption and ML demand forecast with 80 percent prediction intervals" className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={seriesChart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Area type="monotone" dataKey="upper" stroke="none" fill="#99f6e4" fillOpacity={0.45} name="Upper 90%" />
              <Area type="monotone" dataKey="lower" stroke="none" fill="#ffffff" fillOpacity={1} name="Lower 10%" />
              <Line type="monotone" dataKey="actual" stroke="#0B1F3A" strokeWidth={2} dot={false} name="Actual Consumed" />
              <Line type="monotone" dataKey="predicted" stroke="#0D9488" strokeWidth={2.5} dot={false} name="ML Forecast" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Stockout Risk Table with SHAP */}
      <div className="card-panel p-5">
        <h2 className="text-sm font-bold text-navy-900 mb-3">Facility-Medicine Stockout Predictions & SHAP Explainability</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <caption className="sr-only">Facility and medicine stockout risk predictions with SHAP explainability triggers</caption>
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th scope="col" className="py-2 pr-2">Facility</th>
                <th scope="col" className="py-2 pr-2">Medicine</th>
                <th scope="col" className="py-2 pr-2">Stock</th>
                <th scope="col" className="py-2 pr-2">7d Forecast</th>
                <th scope="col" className="py-2 pr-2">Days Cover</th>
                <th scope="col" className="py-2 pr-2">Stockout Prob</th>
                <th scope="col" className="py-2 pr-2">Risk</th>
                <th scope="col" className="py-2 text-right">SHAP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {predictions.slice(0, 30).map((p) => (
                <tr key={`${p.facility_id}-${p.medicine_id}`} className="hover:bg-slate-50">
                  <td className="py-2.5 pr-2 font-medium text-navy-900">{p.facility_name}</td>
                  <td className="py-2.5 pr-2">{p.medicine_name}</td>
                  <td className="py-2.5 pr-2">{p.current_stock}</td>
                  <td className="py-2.5 pr-2">{p.forecast_7d_demand}</td>
                  <td className="py-2.5 pr-2">{p.days_to_stockout}d</td>
                  <td className="py-2.5 pr-2 font-semibold">{(p.stockout_probability * 100).toFixed(1)}%</td>
                  <td className="py-2.5 pr-2">
                    <RiskBadge level={p.risk_category} />
                  </td>
                  <td className="py-2.5 text-right">
                    <button
                      type="button"
                      onClick={() => setSelectedShap(p)}
                      aria-label={`Explain SHAP risk drivers for ${p.medicine_name} at ${p.facility_name}`}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-teal-50 text-teal-800 hover:bg-teal-100 font-semibold"
                    >
                      <BrainCircuit className="w-3.5 h-3.5" aria-hidden="true" /> Explain
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <ShapModal prediction={selectedShap} onClose={() => setSelectedShap(null)} />
    </div>
  );
};
