import React, { useEffect, useRef, useState } from "react";
import { Plus, UserCheck, UserX, X } from "lucide-react";
import { api, extractApiError } from "../api/client";
import { useAccessibleModal } from "../hooks/useAccessibleModal";
import { FacilitySummary, ManagedUser } from "../types";
import { RiskBadge } from "../components/RiskBadge";

export const UsersPage: React.FC = () => {
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [facilities, setFacilities] = useState<Pick<FacilitySummary, "id" | "code" | "name" | "city">[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    role_name: "Inventory Manager",
    facility_id: 1,
  });

  const modalRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  useAccessibleModal(showModal, () => setShowModal(false), modalRef, closeBtnRef);

  const loadData = async () => {
    const [uRes, fRes] = await Promise.all([api.get("/api/users"), api.get("/api/facilities/network-directory")]);
    setUsers(uRes.data.users);
    setFacilities(fRes.data.facilities);
  };

  useEffect(() => {
    loadData();
  }, []);

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      await api.post("/api/users", {
        ...form,
        facility_id: form.role_name === "System Administrator" ? null : Number(form.facility_id),
      });
      setShowModal(false);
      setForm({ full_name: "", email: "", password: "", role_name: "Inventory Manager", facility_id: 1 });
      setMsg("User account created and stored in database.");
      await loadData();
    } catch (error: unknown) {
      setErr(extractApiError(error, "Unable to create user."));
    }
  };

  const toggleActive = async (u: ManagedUser) => {
    setMsg(null);
    try {
      await api.patch(`/api/users/${u.id}`, { is_active: !u.is_active });
      setMsg(`Updated status for ${u.email}.`);
      await loadData();
    } catch (error: unknown) {
      setMsg(extractApiError(error, "Unable to update user status."));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy-900">User & Access Management</h1>
          <p className="text-sm text-slate-600">
            Provision role-based accounts and manage facility access scopes persisted in the database.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowModal(true)}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-xs font-semibold"
        >
          <Plus className="w-4 h-4" aria-hidden="true" /> Create User Account
        </button>
      </div>

      {msg && (
        <div role="status" aria-live="polite" className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-teal-900 text-xs font-medium">
          {msg}
        </div>
      )}

      <div className="card-panel p-5 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <caption className="sr-only">Authorized platform users and their facility role assignments</caption>
          <thead>
            <tr className="border-b border-slate-200 text-slate-600">
              <th scope="col" className="py-2 pr-2">Name</th>
              <th scope="col" className="py-2 pr-2">Email</th>
              <th scope="col" className="py-2 pr-2">Role</th>
              <th scope="col" className="py-2 pr-2">Facility Scope</th>
              <th scope="col" className="py-2 pr-2">Status</th>
              <th scope="col" className="py-2 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {users.map((u) => (
              <tr key={u.id} className="hover:bg-slate-50">
                <td className="py-2.5 pr-2 font-medium text-navy-900">{u.full_name}</td>
                <td className="py-2.5 pr-2">{u.email}</td>
                <td className="py-2.5 pr-2">{u.role}</td>
                <td className="py-2.5 pr-2">{u.facility_name || "All Network Facilities"}</td>
                <td className="py-2.5 pr-2">
                  <RiskBadge level={u.is_active ? "Low" : "rejected"} />
                </td>
                <td className="py-2.5 text-right">
                  <button
                    type="button"
                    onClick={() => toggleActive(u)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-200 hover:bg-slate-100 text-xs font-semibold"
                  >
                    {u.is_active ? (
                      <>
                        <UserX className="w-3.5 h-3.5" aria-hidden="true" /> Deactivate
                      </>
                    ) : (
                      <>
                        <UserCheck className="w-3.5 h-3.5" aria-hidden="true" /> Activate
                      </>
                    )}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-user-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowModal(false);
          }}
        >
          <div ref={modalRef} className="bg-white rounded-2xl max-w-md w-full p-6 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <h2 id="create-user-title" className="text-base font-bold text-navy-900">
                Provision New User Account
              </h2>
              <button
                ref={closeBtnRef}
                type="button"
                onClick={() => setShowModal(false)}
                aria-label="Close create user dialog"
                className="p-1 rounded text-slate-600 hover:text-slate-900"
              >
                <X className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>
            {err && (
              <div role="alert" className="mb-3 p-2.5 rounded bg-rose-50 text-rose-800 text-xs">
                {err}
              </div>
            )}
            <form onSubmit={createUser} className="space-y-3 text-xs">
              <div>
                <label htmlFor="usr-name" className="font-semibold text-slate-700">Full Name</label>
                <input
                  id="usr-name"
                  required
                  value={form.full_name}
                  onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                  className="mt-1 w-full px-3 py-2 border rounded-lg"
                />
              </div>
              <div>
                <label htmlFor="usr-email" className="font-semibold text-slate-700">Institutional Email</label>
                <input
                  id="usr-email"
                  type="email"
                  required
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="mt-1 w-full px-3 py-2 border rounded-lg"
                />
              </div>
              <div>
                <label htmlFor="usr-pass" className="font-semibold text-slate-700">Initial Password</label>
                <input
                  id="usr-pass"
                  type="password"
                  required
                  minLength={8}
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  className="mt-1 w-full px-3 py-2 border rounded-lg"
                />
              </div>
              <div>
                <label htmlFor="usr-role" className="font-semibold text-slate-700">Role</label>
                <select
                  id="usr-role"
                  value={form.role_name}
                  onChange={(e) => setForm({ ...form, role_name: e.target.value })}
                  className="mt-1 w-full px-3 py-2 border rounded-lg"
                >
                  <option value="Authorized Staff">Authorized Staff</option>
                  <option value="Inventory Manager">Inventory Manager</option>
                  <option value="Hospital Administrator">Hospital Administrator</option>
                  <option value="System Administrator">System Administrator</option>
                </select>
              </div>
              {form.role_name !== "System Administrator" && (
                <div>
                  <label htmlFor="usr-fac" className="font-semibold text-slate-700">Assigned Facility</label>
                  <select
                    id="usr-fac"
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
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setShowModal(false)} className="px-4 py-2 rounded-lg border">
                  Cancel
                </button>
                <button type="submit" className="px-4 py-2 rounded-lg bg-navy-900 text-white font-semibold">
                  Create User
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
