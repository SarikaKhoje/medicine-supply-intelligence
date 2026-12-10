import React, { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";

const DashboardPage = lazy(() => import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const FacilitiesPage = lazy(() => import("./pages/FacilitiesPage").then((m) => ({ default: m.FacilitiesPage })));
const InventoryPage = lazy(() => import("./pages/InventoryPage").then((m) => ({ default: m.InventoryPage })));
const PredictionsPage = lazy(() => import("./pages/PredictionsPage").then((m) => ({ default: m.PredictionsPage })));
const ExpiryPage = lazy(() => import("./pages/ExpiryPage").then((m) => ({ default: m.ExpiryPage })));
const RedistributionPage = lazy(() => import("./pages/RedistributionPage").then((m) => ({ default: m.RedistributionPage })));
const ProcurementPage = lazy(() => import("./pages/ProcurementPage").then((m) => ({ default: m.ProcurementPage })));
const SimulatorPage = lazy(() => import("./pages/SimulatorPage").then((m) => ({ default: m.SimulatorPage })));
const AssistantPage = lazy(() => import("./pages/AssistantPage").then((m) => ({ default: m.AssistantPage })));
const ReportsPage = lazy(() => import("./pages/ReportsPage").then((m) => ({ default: m.ReportsPage })));
const UsersPage = lazy(() => import("./pages/UsersPage").then((m) => ({ default: m.UsersPage })));

const PageLoader: React.FC = () => (
  <div role="status" aria-live="polite" className="p-8 text-sm text-slate-600">
    Loading MediSync AI module...
  </div>
);

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div role="status" aria-live="polite" className="min-h-screen flex items-center justify-center bg-slate-50 text-sm text-slate-600">
        Verifying MediSync AI session...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
};

export const AppRoutes: React.FC = () => (
  <Suspense fallback={<PageLoader />}>
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="facilities" element={<FacilitiesPage />} />
        <Route path="inventory" element={<InventoryPage />} />
        <Route path="predictions" element={<PredictionsPage />} />
        <Route path="expiry" element={<ExpiryPage />} />
        <Route path="redistribution" element={<RedistributionPage />} />
        <Route path="procurement" element={<ProcurementPage />} />
        <Route path="simulator" element={<SimulatorPage />} />
        <Route path="assistant" element={<AssistantPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="users" element={<UsersPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  </Suspense>
);

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  );
}
