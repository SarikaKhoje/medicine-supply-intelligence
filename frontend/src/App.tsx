import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { FacilitiesPage } from "./pages/FacilitiesPage";
import { InventoryPage } from "./pages/InventoryPage";
import { PredictionsPage } from "./pages/PredictionsPage";
import { ExpiryPage } from "./pages/ExpiryPage";
import { RedistributionPage } from "./pages/RedistributionPage";
import { ProcurementPage } from "./pages/ProcurementPage";
import { SimulatorPage } from "./pages/SimulatorPage";
import { AssistantPage } from "./pages/AssistantPage";
import { ReportsPage } from "./pages/ReportsPage";

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-sm text-slate-600">
        Verifying MediSync AI session...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
};

export const AppRoutes: React.FC = () => (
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
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>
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
