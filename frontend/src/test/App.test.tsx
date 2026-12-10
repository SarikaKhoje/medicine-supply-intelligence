import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { LoginPage } from "../pages/LoginPage";
import { RiskBadge } from "../components/RiskBadge";
import { ShapModal } from "../components/ShapModal";
import { DashboardPage } from "../pages/DashboardPage";
import { RedistributionPage } from "../pages/RedistributionPage";
import { SimulatorPage } from "../pages/SimulatorPage";
import { api, extractApiError } from "../api/client";
import { StockoutPrediction } from "../types";
import { mockAxiosResponse } from "./mockResponse";

describe("MediSync AI Frontend Components & Accessibility", () => {
  it("renders LoginPage with accessible htmlFor label bindings and quick-fill demo accounts", () => {
    render(
      <AuthProvider>
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>
      </AuthProvider>
    );
    expect(screen.getByRole("heading", { name: "MediSync AI" })).toBeInTheDocument();

    const emailInput = screen.getByLabelText("Institutional Email") as HTMLInputElement;
    const passInput = screen.getByLabelText("Password") as HTMLInputElement;
    expect(emailInput).toHaveAttribute("autocomplete", "email");
    expect(passInput).toHaveAttribute("autocomplete", "current-password");

    const adminBtn = screen.getByText("System Admin");
    fireEvent.click(adminBtn);
    expect(emailInput.value).toBe("admin@medisync.ai");
  });

  it("displays accessible role=alert error banner when LoginPage credentials fail", async () => {
    const spy = vi.spyOn(api, "post").mockRejectedValueOnce({
      response: { data: { detail: "Invalid email or password." } },
    });
    render(
      <AuthProvider>
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>
      </AuthProvider>
    );
    fireEvent.change(screen.getByLabelText("Institutional Email"), { target: { value: "admin@medisync.ai" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "WrongPass123" } });
    fireEvent.click(screen.getByRole("button", { name: /Sign In to MediSync AI/i }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Invalid email or password."));
    spy.mockRestore();
  });

  it("renders RiskBadge with expected clinical tier labels", () => {
    render(
      <div>
        <RiskBadge level="Critical" />
        <RiskBadge level="within_7_days" />
      </div>
    );
    expect(screen.getByText("Critical")).toBeInTheDocument();
    expect(screen.getByText("<= 7 Days")).toBeInTheDocument();
  });

  it("renders ShapModal as accessible dialog supporting Escape dismissal", () => {
    const onClose = vi.fn();
    const samplePred: StockoutPrediction = {
      facility_id: 1,
      facility_name: "Metro Apex Tertiary Hospital",
      facility_code: "FAC-MUM-01",
      medicine_id: 1,
      medicine_name: "Meropenem 1g IV",
      medicine_sku: "MED-001",
      category: "Critical Care",
      is_critical: true,
      current_stock: 38,
      safety_stock: 100,
      incoming_stock: 180,
      avg_daily_consumption: 20.5,
      forecast_7d_demand: 145,
      supplier_lead_time_days: 5,
      stockout_probability: 0.89,
      risk_category: "Critical",
      days_to_stockout: 1.9,
      expected_shortage_qty: 120,
      recommended_intervention: "Immediate redistribution",
      shap_explanation: {
        method: "SHAP TreeExplainer",
        base_value: 0.12,
        predicted_probability: 0.89,
        risk_category: "Critical",
        top_contributions: [
          {
            feature: "days_of_cover",
            label: "Estimated days of inventory cover",
            feature_value: 1.9,
            shap_value: 0.42,
            direction: "increases_risk",
          },
        ],
        plain_language_explanation: "Metro Apex Tertiary Hospital shows Critical stockout risk.",
        suggested_corrective_action: "Immediate redistribution",
      },
    };
    render(<ShapModal prediction={samplePred} onClose={onClose} />);
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByText(/Estimated days of inventory cover/i)).toBeInTheDocument();

    const closeBtn = screen.getByRole("button", { name: /Close SHAP explanation dialog/i });
    expect(document.activeElement).toBe(closeBtn);
    fireEvent.keyDown(window, { key: "Tab" });
    expect(document.activeElement).toBe(closeBtn);

    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("renders DashboardPage with mocked API data and accessible table column scopes", async () => {
    const spy = vi.spyOn(api, "get").mockResolvedValueOnce(
      mockAxiosResponse({
        kpis: {
          total_facilities: 6,
          total_medicines: 32,
          total_stock: 114366,
          critical_shortage_alerts: 14,
          high_risk_medicines: 6,
          near_expiry_batches: 23,
          surplus_inventory_lines: 157,
          pending_transfer_proposals: 37,
          procurement_recommendations: 48,
          network_resilience_score: 91.5,
          resilience_band: "Resilient",
        },
        resilience: {
          overall_score: 91.5,
          resilience_band: "Resilient",
          methodology_note: "Weighted composite operational metric.",
          components: [
            {
              factor: "Critical Medicine Availability",
              key: "critical_medicine_availability",
              score: 88.0,
              weight: 0.25,
              weighted_contribution: 22.0,
              detail: "100/114 critical lines healthy",
            },
          ],
        },
        risk_distribution: [{ name: "Critical", count: 14 }],
        category_stock: [{ category: "Critical Care", units: 12000 }],
        top_stockout_alerts: [],
        top_expiry_alerts: [],
        top_redistribution_proposals: [],
      })
    );

    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("Executive Supply Intelligence")).toBeInTheDocument());
    expect(screen.getByText((114366).toLocaleString())).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
    const headers = screen.getAllByRole("columnheader");
    headers.forEach((th) => expect(th).toHaveAttribute("scope", "col"));
    spy.mockRestore();
  });

  it("renders RedistributionPage filter tabs with ARIA roles", async () => {
    const spy = vi.spyOn(api, "get").mockResolvedValueOnce(
      mockAxiosResponse({ recommendations: [], total: 0 })
    );

    render(
      <AuthProvider>
        <MemoryRouter>
          <RedistributionPage />
        </MemoryRouter>
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByRole("tablist")).toBeInTheDocument());
    const tabs = screen.getAllByRole("tab");
    expect(tabs.length).toBe(4);
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    spy.mockRestore();
  });

  it("renders SimulatorPage with labeled sliders and preset triggers", async () => {
    const spy = vi.spyOn(api, "get").mockResolvedValueOnce(
      mockAxiosResponse({ simulations: [] })
    );

    render(
      <MemoryRouter>
        <SimulatorPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByLabelText(/Scenario Name/i)).toBeInTheDocument());
    expect(screen.getByLabelText(/Demand Multiplier/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Supplier Delay/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Stock Depletion/i)).toBeInTheDocument();
    fireEvent.click(screen.getByText("+100% Severe Crisis"));
    expect((screen.getByLabelText(/Scenario Name/i) as HTMLInputElement).value).toBe("+100% Mass Casualty Crisis");
    spy.mockRestore();
  });

  it("extracts typed API errors cleanly for network and HTTP failures", () => {
    expect(extractApiError(new Error("Custom error"), "Fallback")).toBe("Custom error");
    expect(extractApiError("unknown", "Fallback")).toBe("Fallback");
  });
});
