import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { Layout } from "../components/Layout";
import { StockAdjustmentModal } from "../components/inventory/StockAdjustmentModal";
import { ExpiryPage } from "../pages/ExpiryPage";
import { FacilitiesPage } from "../pages/FacilitiesPage";
import { InventoryPage } from "../pages/InventoryPage";
import { PredictionsPage } from "../pages/PredictionsPage";
import { ProcurementPage } from "../pages/ProcurementPage";
import { AssistantPage } from "../pages/AssistantPage";
import { ReportsPage } from "../pages/ReportsPage";
import { UsersPage } from "../pages/UsersPage";
import { LoginPage } from "../pages/LoginPage";
import { api } from "../api/client";
import { mockAxiosResponse } from "./mockResponse";

describe("All Remaining Pages & Accessibility Controls", () => {
  it("renders ExpiryPage with FEFO summary and table caption", async () => {
    const spy = vi.spyOn(api, "get").mockResolvedValueOnce(
      mockAxiosResponse({
        summary: {
          within_7_days: 2,
          within_15_days: 5,
          within_30_days: 12,
          total_expected_wastage_units: 180,
          total_expected_wastage_value: 2450.5,
        },
        batches: [
          {
            batch_id: 1,
            batch_number: "BCH-DEMO-MERO-EXP14",
            facility_name: "Sahyadri Regional Medical Center",
            medicine_name: "Meropenem 1g IV",
            quantity_on_hand: 220,
            remaining_days: 14,
            expiry_bucket: "within_15_days",
            expected_wastage_units: 95,
            expected_wastage_value: 1757.5,
            fefo_recommendation: "FEFO Priority 1",
          },
        ],
      })
    );

    render(<ExpiryPage />);
    await waitFor(() => expect(screen.getByText("BCH-DEMO-MERO-EXP14")).toBeInTheDocument());
    expect(screen.getByText(/FEFO batch expiry monitoring/i)).toBeInTheDocument();
    spy.mockRestore();
  });

  it("renders FacilitiesPage with accessible chart role and comparison data", async () => {
    const spy = vi.spyOn(api, "get").mockResolvedValueOnce(
      mockAxiosResponse({
        facilities: [
          {
            id: 1,
            code: "FAC-MUM-01",
            name: "Metro Apex Tertiary Hospital",
            city: "Mumbai",
            state: "Maharashtra",
            total_stock_units: 24000,
            bed_capacity: 650,
            active_batches: 58,
            risk_summary: { Critical: 4, High: 2, Low: 26 },
          },
        ],
      })
    );

    render(
      <AuthProvider>
        <MemoryRouter>
          <FacilitiesPage />
        </MemoryRouter>
      </AuthProvider>
    );
    await waitFor(() => expect(screen.getByText("Metro Apex Tertiary Hospital")).toBeInTheDocument());
    expect(screen.getByRole("img", { name: /comparing total medicine stock units/i })).toBeInTheDocument();
    spy.mockRestore();
  });

  it("renders InventoryPage with accessible tabs and tabpanels", async () => {
    const spy = vi.spyOn(api, "get").mockImplementation((url: string) => {
      if (url === "/api/inventory") return Promise.resolve(mockAxiosResponse({ items: [], total_pages: 1 }));
      if (url === "/api/medicines") return Promise.resolve(mockAxiosResponse({ medicines: [] }));
      if (url === "/api/inventory/movements") return Promise.resolve(mockAxiosResponse({ movements: [] }));
      return Promise.resolve(mockAxiosResponse({ facilities: [] }));
    });

    render(
      <AuthProvider>
        <MemoryRouter>
          <InventoryPage />
        </MemoryRouter>
      </AuthProvider>
    );
    await waitFor(() => expect(screen.getByRole("tablist")).toBeInTheDocument());
    expect(screen.getByRole("tabpanel")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /Medicine Catalogue/i }));
    expect(screen.getByRole("tabpanel", { name: /Medicine Catalogue/i })).toBeInTheDocument();
    spy.mockRestore();
  });

  it("renders PredictionsPage with model metrics and accessible chart region", async () => {
    const spy = vi.spyOn(api, "get").mockImplementation((url: string) => {
      if (url === "/api/ai/model-metrics") {
        return Promise.resolve(
          mockAxiosResponse({
            models: [
              {
                model_name: "demand_forecasting",
                algorithm: "gradient_boosting",
                version_tag: "v1",
                train_rows: 49920,
                val_rows: 10560,
                test_rows: 10560,
                metrics: { test_mae: 3.65, test_rmse: 5.53, test_wape: 0.198, baseline_test_mae: 4.24 },
              },
            ],
          })
        );
      }
      if (url === "/api/ai/stockout-predictions") return Promise.resolve(mockAxiosResponse({ predictions: [] }));
      if (url === "/api/facilities") return Promise.resolve(mockAxiosResponse({ facilities: [{ id: 1, name: "Metro Apex" }] }));
      if (url === "/api/medicines") return Promise.resolve(mockAxiosResponse({ medicines: [{ id: 1, name: "Meropenem" }] }));
      return Promise.resolve(mockAxiosResponse({ forecasts: [], historical_30d: [] }));
    });

    render(
      <AuthProvider>
        <MemoryRouter>
          <PredictionsPage />
        </MemoryRouter>
      </AuthProvider>
    );
    await waitFor(() => expect(screen.getByText(/Module A: Demand Forecasting/i)).toBeInTheDocument());
    expect(screen.getByRole("img", { name: /30-day historical actual consumption/i })).toBeInTheDocument();
    spy.mockRestore();
  });

  it("renders ProcurementPage, AssistantPage, and ReportsPage cleanly", async () => {
    const getSpy = vi.spyOn(api, "get").mockResolvedValue(
      mockAxiosResponse({ recommendations: [], total_estimated_cost: 0, purchase_orders: [], logs: [] })
    );
    const postSpy = vi.spyOn(api, "post").mockResolvedValueOnce(
      mockAxiosResponse({ answer: "Meropenem at Metro Apex has 1.9d cover.", intent: "stockout_alerts", grounded_source: "Live DB", supporting_records: [] })
    );

    render(
      <AuthProvider>
        <MemoryRouter>
          <ProcurementPage />
          <AssistantPage />
          <ReportsPage />
        </MemoryRouter>
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByText(/Intelligent Procurement Center/i)).toBeInTheDocument());
    const input = screen.getByLabelText(/Ask a supply-chain intelligence question/i);
    fireEvent.change(input, { target: { value: "Which medicines may run out?" } });
    fireEvent.click(screen.getByRole("button", { name: /^Ask$/i }));

    await waitFor(() => expect(screen.getByText(/Meropenem at Metro Apex has 1.9d cover/i)).toBeInTheDocument());
    expect(screen.getByText("Executive PDF Brief")).toBeInTheDocument();

    getSpy.mockRestore();
    postSpy.mockRestore();
  });

  it("renders Layout with skip-to-content link, navigation landmark, and StockAdjustmentModal focus trap", () => {
    const onClose = vi.fn();
    const onSubmit = vi.fn((e) => e.preventDefault());
    render(
      <AuthProvider>
        <MemoryRouter>
          <Layout />
          <StockAdjustmentModal
            isOpen={true}
            onClose={onClose}
            onSubmit={onSubmit}
            form={{
              facility_id: 1,
              medicine_id: 1,
              batch_number: "BCH-001",
              expiry_date: "2027-01-01",
              quantity_delta: 25,
              movement_type: "receipt",
              notes: "Test",
            }}
            setForm={vi.fn()}
            facilities={[{ id: 1, name: "Metro Apex" }]}
            medicines={[{ id: 1, name: "Meropenem", sku: "MED-001" }]}
          />
        </MemoryRouter>
      </AuthProvider>
    );

    expect(screen.getByText("Skip to main content")).toHaveAttribute("href", "#main-content");
    expect(screen.getByRole("navigation", { name: "Primary Navigation" })).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toHaveAttribute("aria-modal", "true");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("renders LoginPage Create Account tab and UsersPage management table", async () => {
    const spy = vi.spyOn(api, "get").mockImplementation((url: string) => {
      if (url === "/api/auth/registration-options") {
        return Promise.resolve(mockAxiosResponse({ facilities: [{ id: 1, code: "FAC-MUM-01", name: "Metro Apex", city: "Mumbai" }] }));
      }
      if (url === "/api/users") {
        return Promise.resolve(
          mockAxiosResponse({
            users: [
              { id: 1, full_name: "Dr. Aarav Mehta", email: "admin@medisync.ai", role: "System Administrator", facility_name: null, is_active: true },
            ],
          })
        );
      }
      return Promise.resolve(mockAxiosResponse({ facilities: [{ id: 1, name: "Metro Apex" }] }));
    });

    render(
      <AuthProvider>
        <MemoryRouter>
          <LoginPage />
          <UsersPage />
        </MemoryRouter>
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByText("Dr. Aarav Mehta")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("tab", { name: "Create Account" }));
    expect(screen.getByRole("button", { name: /Create Staff Account/i })).toBeInTheDocument();
    spy.mockRestore();
  });
});
