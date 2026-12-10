import React, { useEffect, useState } from "react";
import { Download, FileText, ShieldAlert } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";

export const ReportsPage: React.FC = () => {
  const { user } = useAuth();
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [downloading, setDownloading] = useState<string | null>(null);

  useEffect(() => {
    if (user?.permissions?.view_audit_logs) {
      api.get("/api/reports/audit-logs").then((res) => setAuditLogs(res.data.logs)).catch(() => {});
    }
  }, [user]);

  const downloadFile = async (endpoint: string, filename: string) => {
    setDownloading(filename);
    try {
      const res = await api.get(endpoint, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", filename);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } finally {
      setDownloading(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">Reports, Exports & Security Audit Logs</h1>
        <p className="text-sm text-slate-500">
          Export real-time CSV datasets and executive PDF briefings, and review RBAC security audit trails.
        </p>
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-5 gap-4">
        {[
          { label: "Executive PDF Brief", ep: "/api/reports/export/pdf", file: "medisync_executive_report.pdf", icon: FileText },
          { label: "Stockout Predictions CSV", ep: "/api/reports/export/csv?report_type=stockout", file: "medisync_stockout_report.csv", icon: Download },
          { label: "Batch Inventory CSV", ep: "/api/reports/export/csv?report_type=inventory", file: "medisync_inventory_report.csv", icon: Download },
          { label: "Expiry Intelligence CSV", ep: "/api/reports/export/csv?report_type=expiry", file: "medisync_expiry_report.csv", icon: Download },
          { label: "Procurement Plan CSV", ep: "/api/reports/export/csv?report_type=procurement", file: "medisync_procurement_report.csv", icon: Download },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.file}
              type="button"
              onClick={() => downloadFile(item.ep, item.file)}
              disabled={downloading === item.file}
              className="card-panel p-4 text-left hover:border-teal-500 transition-colors flex flex-col justify-between gap-3"
            >
              <div className="p-2 rounded-lg bg-teal-50 text-teal-700 w-fit">
                <Icon className="w-4 h-4" />
              </div>
              <div>
                <div className="text-xs font-bold text-navy-900">{item.label}</div>
                <div className="text-[11px] text-slate-500 mt-0.5">
                  {downloading === item.file ? "Generating..." : "Click to download"}
                </div>
              </div>
            </button>
          );
        })}
      </div>

      {user?.permissions?.view_audit_logs && (
        <div className="card-panel p-5">
          <div className="flex items-center gap-2 mb-4">
            <ShieldAlert className="w-4 h-4 text-navy-900" />
            <h2 className="text-sm font-bold text-navy-900">Security & Operational Audit Trail</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <caption className="sr-only">Security and operational audit log events</caption>
              <thead>
                <tr className="border-b border-slate-200 text-slate-600">
                  <th scope="col" className="py-2">Timestamp</th>
                  <th scope="col" className="py-2">User</th>
                  <th scope="col" className="py-2">Role</th>
                  <th scope="col" className="py-2">Action</th>
                  <th scope="col" className="py-2">Resource</th>
                  <th scope="col" className="py-2">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {auditLogs.map((l) => (
                  <tr key={l.id}>
                    <td className="py-2 text-slate-500">{new Date(l.created_at).toLocaleString()}</td>
                    <td className="py-2 font-medium text-navy-900">{l.user_email || "system"}</td>
                    <td className="py-2">{l.role_name}</td>
                    <td className="py-2 font-mono text-[11px]">{l.action}</td>
                    <td className="py-2">
                      {l.resource_type} {l.resource_id ? `#${l.resource_id}` : ""}
                    </td>
                    <td className="py-2 text-slate-500">{l.ip_address || "-"}</td>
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
