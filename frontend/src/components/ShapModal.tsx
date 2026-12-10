import React, { useEffect, useRef } from "react";
import { X, BrainCircuit } from "lucide-react";
import { StockoutPrediction } from "../types";
import { RiskBadge } from "./RiskBadge";

interface Props {
  prediction: StockoutPrediction | null;
  onClose: () => void;
}

export const ShapModal: React.FC<Props> = ({ prediction, onClose }) => {
  const closeBtnRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!prediction) return;
    closeBtnRef.current?.focus();
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [prediction, onClose]);

  if (!prediction) return null;
  const shap = prediction.shap_explanation;
  const maxAbs = Math.max(0.01, ...shap.top_contributions.map((c) => Math.abs(c.shap_value)));

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="shap-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-2xl w-full max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-lg bg-teal-50 text-teal-700">
              <BrainCircuit className="w-5 h-5" aria-hidden="true" />
            </div>
            <div>
              <h3 id="shap-modal-title" className="text-base font-semibold text-navy-900">
                SHAP Explainable AI Breakdown
              </h3>
              <p className="text-xs text-slate-600">
                {prediction.facility_name} — {prediction.medicine_name}
              </p>
            </div>
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-500 hover:text-slate-800 hover:bg-slate-100"
            aria-label="Close SHAP explanation dialog"
          >
            <X className="w-5 h-5" aria-hidden="true" />
          </button>
        </div>

        <div className="p-6 space-y-5">
          <div className="grid grid-cols-3 gap-3">
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-xs text-slate-600">Risk Tier</div>
              <div className="mt-1">
                <RiskBadge level={prediction.risk_category} />
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-xs text-slate-600">7d Stockout Probability</div>
              <div className="text-lg font-bold text-navy-900 mt-0.5">
                {(prediction.stockout_probability * 100).toFixed(1)}%
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-xs text-slate-600">Runway Cover</div>
              <div className="text-lg font-bold text-navy-900 mt-0.5">
                {prediction.days_to_stockout} days
              </div>
            </div>
          </div>

          <div className="p-4 rounded-xl bg-teal-50/60 border border-teal-200/80">
            <div className="text-xs font-semibold uppercase tracking-wide text-teal-800 mb-1">
              Model Rationale ({shap.method})
            </div>
            <p className="text-sm text-slate-800 leading-relaxed">{shap.plain_language_explanation}</p>
          </div>

          <div>
            <h4 className="text-sm font-semibold text-navy-900 mb-3">
              Top Feature Attributions (SHAP Log-Odds / Margin Impact)
            </h4>
            <div className="space-y-2.5">
              {shap.top_contributions.map((c) => {
                const widthPct = Math.min(100, Math.round((Math.abs(c.shap_value) / maxAbs) * 100));
                const isPos = c.shap_value > 0;
                return (
                  <div key={c.feature} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="font-medium text-slate-700">
                        {c.label} <span className="text-slate-500">(val: {c.feature_value})</span>
                      </span>
                      <span className={`font-semibold ${isPos ? "text-rose-700" : "text-emerald-700"}`}>
                        {isPos ? "+" : ""}
                        {c.shap_value.toFixed(4)} ({isPos ? "increases risk" : "reduces risk"})
                      </span>
                    </div>
                    <div
                      role="progressbar"
                      aria-label={`${c.label} SHAP impact`}
                      aria-valuenow={widthPct}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      className="h-2 bg-slate-100 rounded-full overflow-hidden"
                    >
                      <div
                        className={`h-full rounded-full ${isPos ? "bg-rose-500" : "bg-emerald-500"}`}
                        style={{ width: `${Math.max(4, widthPct)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200">
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-600 mb-1">
              Recommended Corrective Action
            </div>
            <p className="text-sm font-medium text-navy-900">{shap.suggested_corrective_action}</p>
          </div>
        </div>
      </div>
    </div>
  );
};
