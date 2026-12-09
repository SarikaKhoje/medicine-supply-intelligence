import React from "react";

interface Props {
  level: string;
}

export const RiskBadge: React.FC<Props> = ({ level }) => {
  const styles: Record<string, string> = {
    Critical: "bg-rose-50 text-rose-700 border-rose-200 ring-rose-600/20",
    High: "bg-amber-50 text-amber-700 border-amber-200 ring-amber-600/20",
    Medium: "bg-sky-50 text-sky-700 border-sky-200 ring-sky-600/20",
    Low: "bg-emerald-50 text-emerald-700 border-emerald-200 ring-emerald-600/20",
    expired: "bg-rose-100 text-rose-800 border-rose-300",
    within_7_days: "bg-rose-50 text-rose-700 border-rose-200",
    within_15_days: "bg-amber-50 text-amber-700 border-amber-200",
    within_30_days: "bg-sky-50 text-sky-700 border-sky-200",
    approved: "bg-emerald-50 text-emerald-700 border-emerald-200",
    ordered: "bg-emerald-50 text-emerald-700 border-emerald-200",
    proposed: "bg-indigo-50 text-indigo-700 border-indigo-200",
    recommended: "bg-indigo-50 text-indigo-700 border-indigo-200",
    rejected: "bg-slate-100 text-slate-600 border-slate-200",
  };

  const labelMap: Record<string, string> = {
    within_7_days: "<= 7 Days",
    within_15_days: "<= 15 Days",
    within_30_days: "<= 30 Days",
    expired: "Expired",
  };

  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
        styles[level] || "bg-slate-100 text-slate-700 border-slate-200"
      }`}
    >
      {labelMap[level] || level}
    </span>
  );
};
