export interface UserProfile {
  id: number;
  email: string;
  full_name: string;
  role: string;
  facility_id: number | null;
  facility_name: string | null;
  permissions: Record<string, boolean>;
  is_active: boolean;
}

export interface DashboardResponse {
  kpis: {
    total_facilities: number;
    total_medicines: number;
    total_stock: number;
    critical_shortage_alerts: number;
    high_risk_medicines: number;
    near_expiry_batches: number;
    surplus_inventory_lines: number;
    pending_transfer_proposals: number;
    procurement_recommendations: number;
    network_resilience_score: number;
    resilience_band: string;
  };
  resilience: {
    overall_score: number;
    resilience_band: string;
    methodology_note: string;
    components: Array<{
      factor: string;
      key: string;
      score: number;
      weight: number;
      weighted_contribution: number;
      detail: string;
    }>;
  };
  risk_distribution: Array<{ name: string; count: number }>;
  category_stock: Array<{ category: string; units: number }>;
  top_stockout_alerts: StockoutPrediction[];
  top_expiry_alerts: ExpiryBatchItem[];
  top_redistribution_proposals: RedistributionItem[];
}

export interface ShapContribution {
  feature: string;
  label: string;
  feature_value: number;
  shap_value: number;
  direction: "increases_risk" | "reduces_risk";
}

export interface StockoutPrediction {
  facility_id: number;
  facility_name: string;
  facility_code: string;
  medicine_id: number;
  medicine_name: string;
  medicine_sku: string;
  category: string;
  is_critical: boolean;
  current_stock: number;
  safety_stock: number;
  incoming_stock: number;
  avg_daily_consumption: number;
  forecast_7d_demand: number;
  supplier_lead_time_days: number;
  stockout_probability: number;
  risk_category: "Low" | "Medium" | "High" | "Critical";
  days_to_stockout: number;
  expected_shortage_qty: number;
  recommended_intervention: string;
  shap_explanation: {
    method: string;
    base_value: number;
    predicted_probability: number;
    risk_category: string;
    top_contributions: ShapContribution[];
    plain_language_explanation: string;
    suggested_corrective_action: string;
  };
}

export interface ExpiryBatchItem {
  inventory_id: number;
  batch_id: number;
  batch_number: string;
  facility_id: number;
  facility_name: string;
  facility_code: string;
  medicine_id: number;
  medicine_name: string;
  medicine_sku: string;
  quantity_on_hand: number;
  expiry_date: string;
  remaining_days: number;
  expiry_bucket: string;
  avg_daily_consumption: number;
  expected_wastage_units: number;
  expected_wastage_value: number;
  is_safe_to_distribute: boolean;
  fefo_recommendation: string;
}

export interface RedistributionItem {
  id?: number;
  run_id: string;
  source_facility_id: number;
  source_facility_name: string;
  destination_facility_id: number;
  destination_facility_name: string;
  medicine_id: number;
  medicine_name: string;
  medicine_sku: string;
  batch_id: number;
  batch_number: string;
  batch_expiry_date?: string;
  batch_remaining_days?: number;
  recommended_qty: number;
  expected_arrival_hours: number;
  estimated_shortage_reduction: number;
  estimated_expiry_saved_qty: number;
  transport_cost: number;
  net_benefit_score: number;
  explanation_text: string;
  counterfactual?: any;
  counterfactual_json?: any;
  status?: string;
  created_at?: string;
}

export interface ProcurementItem {
  id: number;
  facility_id: number;
  facility_name: string;
  medicine_id: number;
  medicine_name: string;
  medicine_sku: string;
  supplier_id: number;
  supplier_name: string;
  supplier_lead_time_days: number;
  forecast_demand_replenishment: number;
  safety_stock: number;
  usable_inventory: number;
  confirmed_incoming: number;
  recommended_qty: number;
  priority: "Low" | "Medium" | "High" | "Critical";
  suggested_order_date: string;
  estimated_cost: number;
  stockout_risk_score: number;
  explanation_text: string;
  status: string;
  created_at: string;
}
