import React, { useEffect, useState } from "react";
import { Plus, Search, X } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { RiskBadge } from "../components/RiskBadge";

export const InventoryPage: React.FC = () => {
  const { user } = useAuth();
  const [tab, setTab] = useState<"batches" | "catalogue" | "movements">("batches");
  const [items, setItems] = useState<any[]>([]);
  const [medicines, setMedicines] = useState<any[]>([]);
  const [movements, setMovements] = useState<any[]>([]);
  const [facilities, setFacilities] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [showAdjust, setShowAdjust] = useState(false);
  const [adjustForm, setAdjustForm] = useState({
    facility_id: user?.facility_id || 1,
    medicine_id: 1,
    batch_number: "BCH-NEW-2026",
    expiry_date: "2027-06-30",
    quantity_delta: 50,
    movement_type: "receipt",
    notes: "Verified stock receipt",
  });
  const [msg, setMsg] = useState<string | null>(null);

  const loadInventory = async (p = page) => {
    const res = await api.get("/api/inventory", {
      params: {
        search: search || undefined,
        category: category || undefined,
        page: p,
        page_size: 20,
      },
    });
    setItems(res.data.items);
    setTotalPages(res.data.total_pages);
  };

  useEffect(() => {
    loadInventory(1);
    api.get("/api/medicines").then((r) => setMedicines(r.data.medicines));
    api.get("/api/inventory/movements").then((r) => setMovements(r.data.movements));
    api.get("/api/facilities").then((r) => {
      setFacilities(r.data.facilities);
      if (r.data.facilities.length > 0 && !user?.facility_id) {
        setAdjustForm((f) => ({ ...f, facility_id: r.data.facilities[0].id }));
      }
    });
  }, []);

  useEffect(() => {
    if (!showAdjust) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setShowAdjust(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [showAdjust]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    loadInventory(1);
  };

  const submitAdjustment = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await api.post("/api/inventory", {
        ...adjustForm,
        facility_id: Number(adjustForm.facility_id),
        medicine_id: Number(adjustForm.medicine_id),
        quantity_delta: Number(adjustForm.quantity_delta),
      });
      setShowAdjust(false);
      setMsg("Stock movement recorded and batch balance updated.");
      loadInventory(page);
      api.get("/api/inventory/movements").then((r) => setMovements(r.data.movements));
    } catch (err: any) {
      setMsg(err.response?.data?.detail || "Failed to update inventory.");
    }
  };

  const canManage = user?.permissions?.manage_inventory;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">Medicine Inventory & Batches</h1>
          <p className="text-sm text-slate-600">
            Batch-level stock balances, expiry horizons, supplier traceability, and audit movements.
          </p>
        </div>
        {canManage && (
          <button
            type="button"
            onClick={() => setShowAdjust(true)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
          >
            <Plus className="w-4 h-4" aria-hidden="true" /> Record Stock Movement
          </button>
        )}
      </div>

      {msg && (
        <div role="status" aria-live="polite" className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-teal-900 text-xs font-medium">
          {msg}
        </div>
      )}

      <div role="tablist" aria-label="Inventory Views" className="flex gap-2 border-b border-slate-200">
        {(["batches", "catalogue", "movements"] as const).map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 text-xs font-semibold border-b-2 capitalize transition-colors ${
              tab === t ? "border-teal-600 text-teal-800" : "border-transparent text-slate-600 hover:text-navy-900"
            }`}
          >
            {t === "batches" ? "Batch Inventory" : t === "catalogue" ? "Medicine Catalogue (32)" : "Stock Movement Log"}
          </button>
        ))}
      </div>

      {tab === "batches" && (
        <div className="card-panel p-5 space-y-4">
          <form onSubmit={handleSearch} className="flex flex-wrap gap-3">
            <div className="relative flex-1 min-w-[220px]">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" aria-hidden="true" />
              <input
                aria-label="Search medicine, SKU, batch, or facility"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search medicine, SKU, batch, or facility..."
                className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg text-xs"
              />
            </div>
            <select
              aria-label="Filter by therapeutic category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg text-xs"
            >
              <option value="">All Categories</option>
              <option value="Critical Care">Critical Care</option>
              <option value="Antibiotics">Antibiotics</option>
              <option value="Cardiovascular">Cardiovascular</option>
              <option value="Endocrinology">Endocrinology</option>
              <option value="Emergency">Emergency</option>
              <option value="Respiratory">Respiratory</option>
              <option value="Analgesics">Analgesics</option>
              <option value="Antivirals">Antivirals</option>
            </select>
            <button type="submit" className="px-4 py-2 rounded-lg bg-navy-900 text-white text-xs font-semibold">
              Filter
            </button>
          </form>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-600">
                  <th scope="col" className="py-2 pr-2">Facility</th>
                  <th scope="col" className="py-2 pr-2">Medicine</th>
                  <th scope="col" className="py-2 pr-2">Category</th>
                  <th scope="col" className="py-2 pr-2">Batch #</th>
                  <th scope="col" className="py-2 pr-2">On Hand</th>
                  <th scope="col" className="py-2 pr-2">Safety</th>
                  <th scope="col" className="py-2 pr-2">Expiry</th>
                  <th scope="col" className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((it) => (
                  <tr key={it.id} className="hover:bg-slate-50">
                    <td className="py-2.5 pr-2 font-medium text-navy-900">{it.facility_name}</td>
                    <td className="py-2.5 pr-2">
                      <div className="font-medium">{it.medicine_name}</div>
                      <div className="text-[11px] text-slate-500">{it.medicine_sku}</div>
                    </td>
                    <td className="py-2.5 pr-2">{it.category}</td>
                    <td className="py-2.5 pr-2 font-mono text-[11px]">{it.batch_number}</td>
                    <td className="py-2.5 pr-2 font-semibold">{it.quantity_on_hand}</td>
                    <td className="py-2.5 pr-2 text-slate-600">{it.safety_stock}</td>
                    <td className="py-2.5 pr-2">
                      {it.expiry_date} ({it.remaining_days}d)
                    </td>
                    <td className="py-2.5">
                      <RiskBadge
                        level={
                          it.remaining_days <= 7
                            ? "within_7_days"
                            : it.remaining_days <= 15
                            ? "within_15_days"
                            : it.remaining_days <= 30
                            ? "within_30_days"
                            : "Low"
                        }
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between pt-2 text-xs text-slate-600">
            <span>
              Page {page} of {totalPages}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => {
                  const next = page - 1;
                  setPage(next);
                  loadInventory(next);
                }}
                className="px-3 py-1 rounded border disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => {
                  const next = page + 1;
                  setPage(next);
                  loadInventory(next);
                }}
                className="px-3 py-1 rounded border disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      {tab === "catalogue" && (
        <div className="card-panel p-5 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-600">
                <th scope="col" className="py-2">SKU</th>
                <th scope="col" className="py-2">Medicine Name</th>
                <th scope="col" className="py-2">Category</th>
                <th scope="col" className="py-2">Unit Cost</th>
                <th scope="col" className="py-2">Storage</th>
                <th scope="col" className="py-2">MOQ</th>
                <th scope="col" className="py-2">Primary Supplier</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {medicines.map((m) => (
                <tr key={m.id}>
                  <td className="py-2 font-mono">{m.sku}</td>
                  <td className="py-2 font-medium text-navy-900">
                    {m.name} {m.is_critical && <span className="ml-1 text-[10px] px-1.5 py-0.5 rounded bg-rose-50 text-rose-800">Critical</span>}
                  </td>
                  <td className="py-2">{m.category}</td>
                  <td className="py-2">${m.unit_cost.toFixed(2)}</td>
                  <td className="py-2">{m.storage_temp}</td>
                  <td className="py-2">{m.min_order_qty}</td>
                  <td className="py-2">
                    {m.supplier_name} ({m.supplier_lead_time_days}d lead)
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "movements" && (
        <div className="card-panel p-5 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-600">
                <th scope="col" className="py-2">Timestamp</th>
                <th scope="col" className="py-2">Facility</th>
                <th scope="col" className="py-2">Medicine</th>
                <th scope="col" className="py-2">Type</th>
                <th scope="col" className="py-2">Delta</th>
                <th scope="col" className="py-2">Reference</th>
                <th scope="col" className="py-2">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {movements.map((mv) => (
                <tr key={mv.id}>
                  <td className="py-2 text-slate-600">{new Date(mv.created_at).toLocaleString()}</td>
                  <td className="py-2 font-medium">{mv.facility_name}</td>
                  <td className="py-2">{mv.medicine_name}</td>
                  <td className="py-2 capitalize">{mv.movement_type.replace("_", " ")}</td>
                  <td className={`py-2 font-semibold ${mv.quantity_delta >= 0 ? "text-emerald-700" : "text-rose-700"}`}>
                    {mv.quantity_delta >= 0 ? `+${mv.quantity_delta}` : mv.quantity_delta}
                  </td>
                  <td className="py-2 font-mono text-[11px]">{mv.reference_id}</td>
                  <td className="py-2 text-slate-600">{mv.notes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {showAdjust && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="adjust-stock-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowAdjust(false);
          }}
        >
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <h3 id="adjust-stock-title" className="text-base font-bold text-navy-900">
                Record Stock Receipt / Adjustment
              </h3>
              <button
                type="button"
                onClick={() => setShowAdjust(false)}
                aria-label="Close stock adjustment dialog"
                className="p-1 rounded text-slate-500 hover:text-slate-800"
              >
                <X className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>
            <form onSubmit={submitAdjustment} className="space-y-3 text-xs">
              <div>
                <label htmlFor="adj-facility" className="font-semibold text-slate-700">Facility</label>
                <select
                  id="adj-facility"
                  value={adjustForm.facility_id}
                  onChange={(e) => setAdjustForm({ ...adjustForm, facility_id: Number(e.target.value) })}
                  className="mt-1 w-full px-3 py-2 border rounded-lg"
                >
                  {facilities.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="adj-medicine" className="font-semibold text-slate-700">Medicine</label>
                <select
                  id="adj-medicine"
                  value={adjustForm.medicine_id}
                  onChange={(e) => setAdjustForm({ ...adjustForm, medicine_id: Number(e.target.value) })}
                  className="mt-1 w-full px-3 py-2 border rounded-lg"
                >
                  {medicines.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({m.sku})
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="adj-batch" className="font-semibold text-slate-700">Batch Number</label>
                  <input
                    id="adj-batch"
                    value={adjustForm.batch_number}
                    onChange={(e) => setAdjustForm({ ...adjustForm, batch_number: e.target.value })}
                    className="mt-1 w-full px-3 py-2 border rounded-lg"
                  />
                </div>
                <div>
                  <label htmlFor="adj-expiry" className="font-semibold text-slate-700">Expiry Date</label>
                  <input
                    id="adj-expiry"
                    type="date"
                    value={adjustForm.expiry_date}
                    onChange={(e) => setAdjustForm({ ...adjustForm, expiry_date: e.target.value })}
                    className="mt-1 w-full px-3 py-2 border rounded-lg"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label htmlFor="adj-type" className="font-semibold text-slate-700">Movement Type</label>
                  <select
                    id="adj-type"
                    value={adjustForm.movement_type}
                    onChange={(e) => setAdjustForm({ ...adjustForm, movement_type: e.target.value })}
                    className="mt-1 w-full px-3 py-2 border rounded-lg"
                  >
                    <option value="receipt">Receipt (+)</option>
                    <option value="consumption">Dispense / Consumption (-)</option>
                    <option value="adjustment">Adjustment</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="adj-qty" className="font-semibold text-slate-700">Quantity Delta</label>
                  <input
                    id="adj-qty"
                    type="number"
                    value={adjustForm.quantity_delta}
                    onChange={(e) => setAdjustForm({ ...adjustForm, quantity_delta: Number(e.target.value) })}
                    className="mt-1 w-full px-3 py-2 border rounded-lg"
                  />
                </div>
              </div>
              <div>
                <label htmlFor="adj-notes" className="font-semibold text-slate-700">Notes</label>
                <input
                  id="adj-notes"
                  value={adjustForm.notes}
                  onChange={(e) => setAdjustForm({ ...adjustForm, notes: e.target.value })}
                  className="mt-1 w-full px-3 py-2 border rounded-lg"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowAdjust(false)} className="px-4 py-2 rounded-lg border">
                  Cancel
                </button>
                <button type="submit" className="px-4 py-2 rounded-lg bg-teal-600 text-white font-semibold">
                  Save Movement
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
