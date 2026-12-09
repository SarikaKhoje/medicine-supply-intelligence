import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import { LoginPage } from "../pages/LoginPage";
import { RiskBadge } from "../components/RiskBadge";
import { ShapModal } from "../components/ShapModal";
import { StockoutPrediction } from "../types";

describe("MediSync AI Frontend Components", () => {
  it("renders LoginPage and supports quick-fill demo accounts", () => {
    render(
      <AuthProvider>
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>
      </AuthProvider>
    );
    expect(screen.getByRole("heading", { name: "MediSync AI" })).toBeInTheDocument();
    const adminBtn = screen.getByText("System Admin");
    fireEvent.click(adminBtn);
    const emailInput = screen.getByPlaceholderText("admin@medisync.ai") as HTMLInputElement;
    expect(emailInput.value).toBe("admin@medisync.ai");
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

  it("renders ShapModal with SHAP feature attributions and plain-language rationale", () => {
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
    render(<ShapModal prediction={samplePred} onClose={() => {}} />);
    expect(screen.getByText(/SHAP Explainable AI Breakdown/i)).toBeInTheDocument();
    expect(screen.getByText(/Estimated days of inventory cover/i)).toBeInTheDocument();
  });
});
