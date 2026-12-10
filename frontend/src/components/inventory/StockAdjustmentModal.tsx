import React, { useRef } from "react";
import { X } from "lucide-react";
import { useAccessibleModal } from "../../hooks/useAccessibleModal";
import { FacilitySummary, MedicineItem } from "../../types";

interface AdjustFormState {
  facility_id: number;
  medicine_id: number;
  batch_number: string;
  expiry_date: string;
  quantity_delta: number;
  movement_type: string;
  notes: string;
}

interface Props {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
  form: AdjustFormState;
  setForm: React.Dispatch<React.SetStateAction<AdjustFormState>>;
  facilities: Pick<FacilitySummary, "id" | "name">[];
  medicines: Pick<MedicineItem, "id" | "name" | "sku">[];
}

export const StockAdjustmentModal: React.FC<Props> = ({
  isOpen,
  onClose,
  onSubmit,
  form,
  setForm,
  facilities,
  medicines,
}) => {
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);

  useAccessibleModal(isOpen, onClose, dialogRef, closeBtnRef);

  if (!isOpen) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="adjust-stock-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div ref={dialogRef} className="bg-white rounded-2xl max-w-md w-full p-6 shadow-xl">
        <div className="flex items-center justify-between mb-4">
          <h3 id="adjust-stock-title" className="text-base font-bold text-navy-900">
            Record Stock Receipt / Adjustment
          </h3>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Close stock adjustment dialog"
            className="p-1 rounded text-slate-500 hover:text-slate-800"
          >
            <X className="w-5 h-5" aria-hidden="true" />
          </button>
        </div>
        <form onSubmit={onSubmit} className="space-y-3 text-xs">
          <div>
            <label htmlFor="adj-facility" className="font-semibold text-slate-700">
              Facility
            </label>
            <select
              id="adj-facility"
              value={form.facility_id}
              onChange={(e) => setForm({ ...form, facility_id: Number(e.target.value) })}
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
            <label htmlFor="adj-medicine" className="font-semibold text-slate-700">
              Medicine
            </label>
            <select
              id="adj-medicine"
              value={form.medicine_id}
              onChange={(e) => setForm({ ...form, medicine_id: Number(e.target.value) })}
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
              <label htmlFor="adj-batch" className="font-semibold text-slate-700">
                Batch Number
              </label>
              <input
                id="adj-batch"
                value={form.batch_number}
                onChange={(e) => setForm({ ...form, batch_number: e.target.value })}
                className="mt-1 w-full px-3 py-2 border rounded-lg"
              />
            </div>
            <div>
              <label htmlFor="adj-expiry" className="font-semibold text-slate-700">
                Expiry Date
              </label>
              <input
                id="adj-expiry"
                type="date"
                value={form.expiry_date}
                onChange={(e) => setForm({ ...form, expiry_date: e.target.value })}
                className="mt-1 w-full px-3 py-2 border rounded-lg"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="adj-type" className="font-semibold text-slate-700">
                Movement Type
              </label>
              <select
                id="adj-type"
                value={form.movement_type}
                onChange={(e) => setForm({ ...form, movement_type: e.target.value })}
                className="mt-1 w-full px-3 py-2 border rounded-lg"
              >
                <option value="receipt">Receipt (+)</option>
                <option value="consumption">Dispense / Consumption (-)</option>
                <option value="adjustment">Adjustment</option>
              </select>
            </div>
            <div>
              <label htmlFor="adj-qty" className="font-semibold text-slate-700">
                Quantity Delta
              </label>
              <input
                id="adj-qty"
                type="number"
                value={form.quantity_delta}
                onChange={(e) => setForm({ ...form, quantity_delta: Number(e.target.value) })}
                className="mt-1 w-full px-3 py-2 border rounded-lg"
              />
            </div>
          </div>
          <div>
            <label htmlFor="adj-notes" className="font-semibold text-slate-700">
              Notes
            </label>
            <input
              id="adj-notes"
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
              className="mt-1 w-full px-3 py-2 border rounded-lg"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg border">
              Cancel
            </button>
            <button type="submit" className="px-4 py-2 rounded-lg bg-teal-600 text-white font-semibold">
              Save Movement
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
