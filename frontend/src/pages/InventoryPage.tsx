import React, { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { api, extractApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { FacilitySummary, InventoryBatchItem, MedicineItem, StockMovementItem } from "../types";
import { InventoryBatchesTab } from "../components/inventory/InventoryBatchesTab";
import { InventoryCatalogueTab } from "../components/inventory/InventoryCatalogueTab";
import { InventoryMovementsTab } from "../components/inventory/InventoryMovementsTab";
import { StockAdjustmentModal } from "../components/inventory/StockAdjustmentModal";

export const InventoryPage: React.FC = () => {
  const { user } = useAuth();
  const [tab, setTab] = useState<"batches" | "catalogue" | "movements">("batches");
  const [items, setItems] = useState<InventoryBatchItem[]>([]);
  const [medicines, setMedicines] = useState<MedicineItem[]>([]);
  const [movements, setMovements] = useState<StockMovementItem[]>([]);
  const [facilities, setFacilities] = useState<FacilitySummary[]>([]);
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

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    loadInventory(1);
  };

  const handlePageChange = (nextPage: number) => {
    setPage(nextPage);
    loadInventory(nextPage);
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
    } catch (err: unknown) {
      setMsg(extractApiError(err, "Failed to update inventory."));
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
            id={`tab-${t}`}
            type="button"
            role="tab"
            aria-selected={tab === t}
            aria-controls={`panel-${t}`}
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
        <InventoryBatchesTab
          items={items}
          search={search}
          setSearch={setSearch}
          category={category}
          setCategory={setCategory}
          page={page}
          totalPages={totalPages}
          onSearch={handleSearch}
          onPageChange={handlePageChange}
        />
      )}

      {tab === "catalogue" && <InventoryCatalogueTab medicines={medicines} />}
      {tab === "movements" && <InventoryMovementsTab movements={movements} />}

      <StockAdjustmentModal
        isOpen={showAdjust}
        onClose={() => setShowAdjust(false)}
        onSubmit={submitAdjustment}
        form={adjustForm}
        setForm={setAdjustForm}
        facilities={facilities}
        medicines={medicines}
      />
    </div>
  );
};
