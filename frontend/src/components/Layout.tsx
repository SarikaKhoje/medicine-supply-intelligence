import React, { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowLeftRight,
  Bot,
  Building2,
  CalendarClock,
  FileBarChart2,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  ShieldCheck,
  ShoppingCart,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const NAV_ITEMS = [
  { to: "/", label: "Executive Dashboard", icon: LayoutDashboard },
  { to: "/facilities", label: "Facility Management", icon: Building2 },
  { to: "/inventory", label: "Medicine Inventory", icon: Package },
  { to: "/predictions", label: "AI Prediction Center", icon: Activity },
  { to: "/expiry", label: "Expiry Intelligence", icon: CalendarClock },
  { to: "/redistribution", label: "Redistribution Center", icon: ArrowLeftRight },
  { to: "/procurement", label: "Procurement Center", icon: ShoppingCart },
  { to: "/simulator", label: "What-If Simulator", icon: FlaskConical },
  { to: "/assistant", label: "AI Decision Assistant", icon: Bot },
  { to: "/reports", label: "Reports & Analytics", icon: FileBarChart2 },
];

export const Layout: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen flex bg-slate-50">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:px-4 focus:py-2 focus:rounded-lg focus:bg-teal-600 focus:text-white focus:text-xs focus:font-semibold"
      >
        Skip to main content
      </a>

      {/* Sidebar */}
      <aside
        id="sidebar-nav"
        aria-label="Sidebar Navigation"
        className={`fixed inset-y-0 left-0 z-40 w-64 bg-navy-900 text-white flex flex-col transition-transform duration-200 lg:translate-x-0 lg:static ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="px-5 py-5 border-b border-white/10 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-teal-500 flex items-center justify-center shadow-sm">
              <ShieldCheck className="w-5 h-5 text-white" aria-hidden="true" />
            </div>
            <div>
              <div className="font-bold text-base tracking-tight">MediSync AI</div>
              <div className="text-[11px] text-teal-300 font-medium">Supply Intelligence</div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="lg:hidden p-1 text-slate-300 hover:text-white rounded"
            aria-label="Close navigation menu"
          >
            <X className="w-5 h-5" aria-hidden="true" />
          </button>
        </div>

        <nav aria-label="Primary Navigation" className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {[
            ...NAV_ITEMS,
            ...(user?.permissions?.cross_facility ? [{ to: "/users", label: "User Management", icon: Users }] : []),
          ].map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-teal-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-white/10 hover:text-white"
                }`
              }
            >
              <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="p-4 border-t border-white/10 bg-navy-800/60">
          <div className="text-xs font-semibold text-white truncate">{user?.full_name}</div>
          <div className="text-[11px] text-teal-300 truncate">{user?.role}</div>
          <div className="text-[11px] text-slate-300 truncate mt-0.5">
            {user?.facility_name || "All Network Facilities"}
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="mt-3 w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-medium text-white transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white border-b border-slate-200 px-4 lg:px-8 flex items-center justify-between sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
              aria-label="Open navigation menu"
              aria-expanded={mobileOpen}
              aria-controls="sidebar-nav"
            >
              <Menu className="w-5 h-5" aria-hidden="true" />
            </button>
            <span className="text-xs font-medium text-slate-600 hidden sm:inline">
              Predict Shortages. Prevent Waste. Connect Healthcare.
            </span>
          </div>

          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-medium">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
              ML + MILP Active
            </span>
            <span className="text-xs text-slate-600 hidden md:inline">{user?.email}</span>
          </div>
        </header>

        <main id="main-content" tabIndex={-1} className="flex-1 p-4 lg:p-8 max-w-[1440px] w-full mx-auto focus:outline-none">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
