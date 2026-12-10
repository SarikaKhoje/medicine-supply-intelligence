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

export interface CounterfactualSummary {
  without_intervention?: {
    unmet_demand_units?: number;
    expected_expiry_wastage_units?: number;
    estimated_loss_usd?: number;
  };
  with_intervention?: {
    unmet_demand_units?: number;
    expected_expiry_wastage_units?: number;
    transfer_cost_usd?: number;
  };
  impact?: {
    shortage_reduction_units?: number;
    wastage_reduction_units?: number;
    estimated_net_financial_savings_usd?: number;
  };
  [key: string]: unknown;
}

export interface FacilitySummary {
  id: number;
  code: string;
  name: string;
  facility_type?: string;
  city: string;
  state: string;
  bed_capacity: number;
  storage_capacity_units?: number;
  total_stock_units: number;
  active_batches: number;
  risk_summary?: Record<string, number>;
}

export interface FacilityDetailResponse {
  facility: FacilitySummary;
  stockout_risks: StockoutPrediction[];
}

export interface MedicineItem {
  id: number;
  sku: string;
  name: string;
  category: string;
  unit_cost: number;
  storage_temp: string;
  min_order_qty: number;
  is_critical: boolean;
  supplier_name?: string;
  supplier_lead_time_days?: number;
}

export interface InventoryBatchItem {
  id: number;
  facility_id: number;
  facility_name: string;
  medicine_id: number;
  medicine_name: string;
  medicine_sku: string;
  category: string;
  batch_number: string;
  quantity_on_hand: number;
  safety_stock: number;
  expiry_date: string;
  remaining_days: number;
}

export interface StockMovementItem {
  id: number;
  created_at: string;
  facility_name: string;
  medicine_name: string;
  movement_type: string;
  quantity_delta: number;
  reference_id: string;
  notes: string;
}

export interface ManagedUser {
  id: number;
  full_name: string;
  email: string;
  role: string;
  facility_id?: number | null;
  facility_name: string | null;
  is_active: boolean;
}

export interface PurchaseOrderItem {
  id: number;
  po_number: string;
  facility_name: string;
  medicine_name: string;
  supplier_name: string;
  quantity_ordered: number;
  total_cost: number;
  order_date: string;
  expected_delivery_date: string;
  status: string;
}

export interface StockoutTestMetrics {
  roc_auc: number;
  recall: number;
  precision: number;
  f1_score: number;
  accuracy: number;
  confusion_matrix?: number[][];
}

export interface ModelVersionMetric {
  id?: number;
  model_name: string;
  algorithm: string;
  version_tag: string;
  train_rows: number;
  val_rows: number;
  test_rows: number;
  metrics: {
    selected_model?: string;
    decision_threshold?: number;
    test_mae?: number;
    test_rmse?: number;
    test_wape?: number;
    baseline_test_mae?: number;
    class_imbalance?: {
      positive_stockout_rate: number;
    };
    test_metrics?: StockoutTestMetrics;
  };
}

export interface ForecastDailyPoint {
  date: string;
  predicted: number;
  lower_bound: number;
  upper_bound: number;
}

export interface HistoricalDemandPoint {
  date: string;
  actual_consumed: number;
}

export interface ForecastPairSummary {
  facility_id: number;
  medicine_id: number;
  forecast_7d: number;
  forecast_15d: number;
  forecast_30d: number;
  lower_30d: number;
  upper_30d: number;
  daily_forecast?: ForecastDailyPoint[];
}

export interface ForecastChartRow {
  date: string;
  actual: number | null;
  predicted: number | null;
  lower: number | null;
  upper: number | null;
}

export interface AssistantRecord {
  [key: string]: string | number | boolean | null | undefined;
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
  counterfactual?: CounterfactualSummary;
  counterfactual_json?: CounterfactualSummary;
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
