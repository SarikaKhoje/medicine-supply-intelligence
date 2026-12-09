import React, { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Building2, Plus, X } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { RiskBadge } from "../components/RiskBadge";

const facSchema = z.object({
  code: z.string().min(3).max(32),
  name: z.string().min(3).max(160),
  facility_type: z.string().min(3).max(80),
  city: z.string().min(2).max(80),
  state: z.string().min(2).max(80),
  latitude: z.coerce.number().min(-90).max(90),
  longitude: z.coerce.number().min(-180).max(180),
  bed_capacity: z.coerce.number().int().min(0).max(10000),
  storage_capacity_units: z.coerce.number().int().min(100).max(10000000),
});

type FacFormValues = z.infer<typeof facSchema>;

export const FacilitiesPage: React.FC = () => {
  const { user } = useAuth();
  const [facilities, setFacilities] = useState<any[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<any | null>(null);
  const [showModal, setShowModal] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<FacFormValues>({
    resolver: zodResolver(facSchema),
    defaultValues: {
      facility_type: "District General Hospital",
      state: "Maharashtra",
      latitude: 19.1,
      longitude: 72.9,
      bed_capacity: 250,
      storage_capacity_units: 90000,
    },
  });

  const loadFacilities = async () => {
    const res = await api.get("/api/facilities");
    setFacilities(res.data.facilities);
  };

  useEffect(() => {
    loadFacilities();
  }, []);

  const inspectFacility = async (id: number) => {
    const res = await api.get(`/api/facilities/${id}`);
    setSelectedDetail(res.data);
  };

  const onCreate = async (values: FacFormValues) => {
    setError(null);
    try {
      await api.post("/api/facilities", values);
      reset();
      setShowModal(false);
      await loadFacilities();
    } catch (err: any) {
      setError(err.response?.data?.detail || "Unable to create facility.");
    }
  };

  const canCreate = user?.permissions?.cross_facility && user?.permissions?.manage_facilities;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Facility Management</h1>
          <p className="text-sm text-slate-500">
            Compare multi-hospital capacity, stock levels, and facility-level risk exposure.
          </p>
        </div>
        {canCreate && (
          <button
            onClick={() => setShowModal(true)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-xs font-semibold"
          >
            <Plus className="w-4 h-4" /> Register Facility
          </button>
        )}
      </div>

      <div className="card-panel p-5">
        <h2 className="text-sm font-semibold text-navy-900 mb-4">Facility Stock & Risk Comparison</h2>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={facilities}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="code" tick={{ fontSize: 12 }} />
              <YAxis tick={{ fontSize: 12 }} />
              <Tooltip />
              <Bar dataKey="total_stock_units" name="Stock Units" fill="#0D9488" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {facilities.map((f) => (
          <div key={f.id} className="card-panel p-5 flex flex-col justify-between">
            <div>
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="p-2 rounded-lg bg-navy-900/5 text-navy-900">
                    <Building2 className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="font-semibold text-sm text-navy-900">{f.name}</div>
                    <div className="text-xs text-slate-500">
                      {f.code} • {f.city}, {f.state}
                    </div>
                  </div>
                </div>
              </div>
              <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
                <div className="p-2 rounded bg-slate-50">
                  <div className="text-slate-500">Total Stock</div>
                  <div className="font-bold text-navy-900">{f.total_stock_units.toLocaleString()}</div>
                </div>
                <div className="p-2 rounded bg-slate-50">
                  <div className="text-slate-500">Beds / Batches</div>
                  <div className="font-bold text-navy-900">
                    {f.bed_capacity} / {f.active_batches}
                  </div>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                <span className="text-[11px] px-2 py-0.5 rounded bg-rose-50 text-rose-700 font-semibold">
                  Critical: {f.risk_summary?.Critical ?? 0}
                </span>
                <span className="text-[11px] px-2 py-0.5 rounded bg-amber-50 text-amber-700 font-semibold">
                  High: {f.risk_summary?.High ?? 0}
                </span>
                <span className="text-[11px] px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 font-semibold">
                  Low: {f.risk_summary?.Low ?? 0}
                </span>
              </div>
            </div>
            <button
              onClick={() => inspectFacility(f.id)}
              className="mt-4 w-full py-2 rounded-lg border border-slate-200 hover:border-teal-500 hover:bg-teal-50/40 text-xs font-semibold text-navy-900 transition-colors"
            >
              Inspect Facility Inventory & Risks
            </button>
          </div>
        ))}
      </div>

      {selectedDetail && (
        <div className="card-panel p-6">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-navy-900">
                {selectedDetail.facility.name} — Live Risk & Batch Snapshot
              </h3>
              <p className="text-xs text-slate-500">{selectedDetail.facility.facility_type}</p>
            </div>
            <button
              onClick={() => setSelectedDetail(null)}
              className="text-xs text-slate-500 hover:text-slate-900"
            >
              Close
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2">Medicine</th>
                  <th className="py-2">Stock</th>
                  <th className="py-2">Daily Demand</th>
                  <th className="py-2">Cover</th>
                  <th className="py-2">Risk</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {selectedDetail.stockout_risks.slice(0, 12).map((r: any) => (
                  <tr key={r.medicine_id}>
                    <td className="py-2 font-medium text-navy-900">{r.medicine_name}</td>
                    <td className="py-2">{r.current_stock}</td>
                    <td className="py-2">{r.avg_daily_consumption}/day</td>
                    <td className="py-2">{r.days_to_stockout}d</td>
                    <td className="py-2">
                      <RiskBadge level={r.risk_category} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-bold text-navy-900">Register New Healthcare Facility</h3>
              <button onClick={() => setShowModal(false)}>
                <X className="w-5 h-5 text-slate-400" />
              </button>
            </div>
            {error && <div className="mb-3 p-2.5 rounded bg-rose-50 text-rose-700 text-xs">{error}</div>}
            <form onSubmit={handleSubmit(onCreate)} className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="font-semibold text-slate-700">Code</label>
                <input {...register("code")} placeholder="FAC-AUR-07" className="mt-1 w-full px-3 py-2 border rounded-lg" />
                {errors.code && <p className="text-rose-600 mt-0.5">{errors.code.message}</p>}
              </div>
              <div>
                <label className="font-semibold text-slate-700">Facility Type</label>
                <input {...register("facility_type")} className="mt-1 w-full px-3 py-2 border rounded-lg" />
              </div>
              <div className="col-span-2">
                <label className="font-semibold text-slate-700">Facility Name</label>
                <input {...register("name")} placeholder="Aurangabad Medical Institute" className="mt-1 w-full px-3 py-2 border rounded-lg" />
              </div>
              <div>
                <label className="font-semibold text-slate-700">City</label>
                <input {...register("city")} placeholder="Aurangabad" className="mt-1 w-full px-3 py-2 border rounded-lg" />
              </div>
              <div>
                <label className="font-semibold text-slate-700">State</label>
                <input {...register("state")} className="mt-1 w-full px-3 py-2 border rounded-lg" />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Bed Capacity</label>
                <input type="number" {...register("bed_capacity")} className="mt-1 w-full px-3 py-2 border rounded-lg" />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Storage Capacity</label>
                <input type="number" {...register("storage_capacity_units")} className="mt-1 w-full px-3 py-2 border rounded-lg" />
              </div>
              <div className="col-span-2 flex justify-end gap-2 mt-2">
                <button type="button" onClick={() => setShowModal(false)} className="px-4 py-2 rounded-lg border">
                  Cancel
                </button>
                <button type="submit" disabled={isSubmitting} className="px-4 py-2 rounded-lg bg-navy-900 text-white font-semibold">
                  Create Facility
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
