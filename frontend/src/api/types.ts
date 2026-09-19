export type RackColor = 'green' | 'yellow' | 'red' | 'blue' | 'grey';
export type NavTab = 'overview' | 'warehouse' | 'inventory' | 'finance' | 'automations' | 'intelligence';
export type WarehouseViewMode =
  | 'current_inventory'
  | 'predicted_shortages'
  | 'overstock_risk'
  | 'demand_intensity'
  | 'inventory_value'
  | 'recommended_movements';

export interface Warehouse {
  id: number;
  code: string;
  name: string;
  city: string;
  country: string;
  address: string;
  capacity_units: number;
  storage_cost_per_unit: number;
  latitude: number;
  longitude: number;
  dock_count: number;
  is_active: boolean;
  used_units: number;
  utilization_pct: number;
}

export interface Supplier {
  id: number;
  code: string;
  name: string;
  contact_email: string;
  phone: string;
  country: string;
  lead_time_days: number;
  reliability_score: number;
}

export interface SceneRackItem {
  inventory_record_id: number;
  product_id: number;
  sku: string;
  name: string;
  category: string;
  level: number;
  bin: number;
  quantity_on_hand: number;
  quantity_reserved: number;
  available_quantity: number;
  max_capacity: number;
  min_stock_threshold: number;
  supplier_name: string;
  lead_time_days: number;
  historical_30d_demand: number;
  predicted_7d_demand: number;
  predicted_30d_demand: number;
  coverage_days: number | null;
  expected_stockout_date: string | null;
  rack_color: RackColor;
  status_label: string;
  calculation_basis: string;
  recommended_reorder_qty: number;
  recommended_action: string;
  plain_headline?: string;
  plain_explanation?: string;
  action_type?: 'create_order' | 'add_stock' | 'pause_reorder' | 'none';
  supplier_id?: number | null;
  unit_cost: number;
  selling_price: number;
  inventory_value: number;
  stockout_probability: number;
  financial_impact: number;
}

export interface SceneRack {
  rack_key: string;
  aisle: string;
  rack: number;
  rack_color: RackColor;
  status_label: string;
  total_units: number;
  items: SceneRackItem[];
}

export interface SceneDock {
  dock_number: number;
  status: 'available' | 'occupied';
  shipment: {
    order_number: string;
    shipment_number: string;
    direction: string;
    status: string;
    truck_code: string;
    cargo_qty: number;
    weight_kg: number;
    destination: string;
  } | null;
}

export interface SceneTruck {
  truck_code: string;
  dock_number: number;
  on_site: boolean;
  status: string;
  order_number: string;
  direction: string;
  cargo_qty: number;
  weight_kg: number;
}

export interface SceneSite {
  id: number;
  code: string;
  name: string;
  city: string;
  country: string;
  capacity_units: number;
  used_units: number;
  utilization_pct: number;
  racks: SceneRack[];
  docks: SceneDock[];
  trucks: SceneTruck[];
}

export interface InventoryItem {
  id: number;
  warehouse_id: number;
  warehouse_code: string;
  warehouse_name: string;
  product_id: number | null;
  sku: string | null;
  product_name: string | null;
  category: string | null;
  unit: string | null;
  unit_weight_kg: number | null;
  unit_cost?: number | null;
  selling_price?: number | null;
  min_order_qty?: number | null;
  min_stock_threshold: number | null;
  safety_stock: number | null;
  supplier_id: number | null;
  supplier_name: string | null;
  supplier_lead_time_days: number | null;
  aisle: string;
  rack: number;
  level: number;
  bin: number;
  quantity_on_hand: number;
  quantity_reserved: number;
  available_quantity: number;
  max_capacity: number;
  is_active: boolean;
  is_demo: boolean;
  is_archived?: boolean;
  status_color: RackColor;
  status_label: string;
  updated_at: string;
}

export interface StockMovement {
  id: number;
  warehouse_id: number;
  warehouse_name: string;
  product_id: number;
  sku: string;
  product_name: string;
  movement_type: string;
  quantity_delta: number;
  quantity_after: number;
  reference: string;
  notes: string;
  is_demo: boolean;
  created_at: string;
}

export interface Order {
  id: number;
  order_number: string;
  direction: 'inbound' | 'outbound';
  warehouse_id: number;
  warehouse_name: string;
  supplier_id: number | null;
  counterpart_name: string;
  destination_city: string;
  destination_country: string;
  status: 'pending' | 'confirmed' | 'in_transit' | 'delivered' | 'cancelled';
  priority: 'normal' | 'urgent';
  expected_date: string;
  completed_at: string | null;
  notes: string;
  is_demo: boolean;
  created_at: string;
  items: {
    id: number;
    product_id: number;
    sku: string;
    product_name: string;
    quantity: number;
    unit_weight_kg: number;
    total_weight_kg: number;
  }[];
  shipment: {
    id: number;
    shipment_number: string;
    carrier: string;
    dock_number: number;
    truck_code: string;
    total_cargo_qty: number;
    total_weight_kg: number;
    status: string;
    destination: string;
    eta_date: string;
    dispatched_at: string | null;
    delivered_at: string | null;
  } | null;
}

export interface StockRisk {
  inventory_record_id: number;
  product_id: number;
  sku: string;
  product_name: string;
  category: string;
  warehouse_id: number;
  warehouse_code: string;
  warehouse_name: string;
  aisle: string;
  rack: number;
  current_available: number;
  incoming_qty: number;
  min_stock_threshold: number;
  safety_stock: number;
  supplier_lead_time_days: number;
  avg_daily_forecast: number;
  forecast_7d_demand: number;
  forecast_30d_demand: number;
  coverage_days: number | null;
  expected_stockout_date: string | null;
  severity: 'critical' | 'high' | 'medium' | 'healthy' | 'excess' | 'inactive';
  rack_color: RackColor;
  status_label: string;
  calculation_basis: string;
  recommended_reorder_qty: number;
  recommendation_reason: string;
  plain_headline?: string;
  plain_explanation?: string;
  action_type?: string;
  trend_direction?: string;
  stockout_probability?: number;
  risk_model_basis?: string;
}

export interface ActionableRecommendation {
  inventory_record_id: number;
  product_id: number;
  sku: string;
  product_name: string;
  warehouse_id: number;
  warehouse_name: string;
  aisle: string;
  rack: number;
  current_available: number;
  incoming_qty: number;
  supplier_id: number | null;
  supplier_name: string;
  recommended_reorder_qty: number;
  severity: string;
  rack_color: RackColor;
  headline: string;
  explanation: string;
  reason: string;
  action_type: 'create_order' | 'add_stock' | 'pause_reorder' | 'none';
}

export interface UpcomingDelivery {
  id: number;
  order_number: string;
  direction: 'inbound' | 'outbound';
  warehouse_id: number;
  warehouse_name: string;
  counterpart_name: string;
  destination_city: string;
  expected_date: string;
  status: string;
  total_qty: number;
  items_summary: string;
}

export interface FinanceOverview {
  currency: string;
  cashflow_series?: { date: string; actual_spend: number; committed: number; revenue: number }[];
  budget: {
    id: number;
    name: string;
    period_type: string;
    start_date: string;
    end_date: string;
    total_budget: number;
    completed_expenditure: number;
    committed_expenditure: number;
    available_budget: number;
    utilization_pct: number;
  };
  performance: {
    sales_revenue: number;
    gross_profit: number;
    inventory_valuation: number;
    potential_retail_value: number;
  };
  predictive: {
    expected_30d_purchase_cost: number;
    budget_shortfall: number;
    is_budget_insufficient: boolean;
    overstock_capital_exposure: number;
    stockout_margin_at_risk: number;
    days_until_budget_exhaustion: number | null;
    predicted_exhaustion_date: string | null;
    pending_drafts_count: number;
    pending_drafts_value: number;
  };
}

export interface FinancialTransaction {
  id: number;
  tx_type: string;
  status: string;
  amount: number;
  currency: string;
  category: string;
  reference: string;
  description: string;
  tx_date: string;
}

export interface PurchaseOrderDraft {
  id: number;
  draft_number: string;
  warehouse_id: number;
  warehouse_name: string;
  product_id: number;
  sku: string;
  product_name: string;
  supplier_id: number | null;
  supplier_name: string;
  quantity: number;
  unit_cost: number;
  total_cost: number;
  status: string;
  source: string;
  reason: string;
  approved_order_id: number | null;
  created_at: string;
}

export interface OptimizationPlan {
  budget_limit: number;
  total_recommended_cost: number;
  remaining_budget: number;
  unconstrained_needed_cost: number;
  budget_shortfall: number;
  expected_profit_protected: number;
  recommended_items: {
    product_id: number;
    sku: string;
    product_name: string;
    warehouse_id: number;
    warehouse_name: string;
    supplier_name: string;
    unit_cost: number;
    unit_margin: number;
    moq: number;
    desired_qty: number;
    optimized_qty: number;
    estimated_cost: number;
    expected_profit: number;
    stockout_probability: number;
    priority_reason: string;
  }[];
  deferred_items: {
    product_id: number;
    sku: string;
    product_name: string;
    desired_qty: number;
    estimated_cost: number;
    stockout_probability: number;
    defer_reason: string;
  }[];
  comparison_vs_fixed_threshold: {
    milp_budget_compliant: boolean;
    fixed_budget_compliant: boolean;
    fixed_threshold_cost: number;
    milp_cost: number;
    shortage_risk_covered_pct: number;
    fixed_shortage_risk_covered_pct: number;
    purchasing_efficiency_gain_pct: number;
  };
}

export interface AnomalyAlert {
  id: number;
  category: string;
  severity: string;
  warehouse_id: number | null;
  product_id: number | null;
  anomaly_score: number;
  title: string;
  explanation: string;
  status: string;
  is_simulated: boolean;
  detected_at: string;
}

export interface ApprovalRequestItem {
  id: number;
  approval_type: string;
  title: string;
  description: string;
  status: string;
  workflow_execution_id: number | null;
  estimated_cost: number;
  payload: Record<string, unknown>;
  created_at: string;
  decided_at: string | null;
}

export interface WorkflowNodeDef {
  id: string;
  type: string;
  label: string;
  position: { x: number; y: number };
  config: Record<string, unknown>;
}

export interface WorkflowEdgeDef {
  id: string;
  source: string;
  target: string;
  condition?: string;
  label?: string;
}

export interface WorkflowDef {
  id: number;
  slug: string;
  name: string;
  description: string;
  template_key: string | null;
  is_active: boolean;
  schedule_cron: string | null;
  trigger_type: string;
  nodes: WorkflowNodeDef[];
  edges: WorkflowEdgeDef[];
  last_execution: {
    id: number;
    status: string;
    summary: string;
    started_at: string;
  } | null;
  updated_at: string;
}

export interface WorkflowExecution {
  id: number;
  workflow_id: number;
  workflow_name: string;
  trigger_source: string;
  status: string;
  summary: string;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
  node_logs: {
    id: number;
    node_id: string;
    node_label: string;
    node_category: string;
    status: string;
    output_summary: string;
    duration_ms: number;
    executed_at: string;
  }[];
}

export interface DashboardOverview {
  kpis: {
    total_inventory_units: number;
    total_capacity_units: number;
    capacity_utilization_pct: number;
    active_orders_count: number;
    predicted_shortages_count: number;
    critical_stockouts_count: number;
    recommended_replenishments_count: number;
    trained_models_count: number;
  };
  shortage_alerts: StockRisk[];
  recommended_replenishments: StockRisk[];
  demand_history_30d: { date: string; actual: number }[];
  demand_forecast_30d: { date: string; yhat: number; yhat_lower: number; yhat_upper: number; baseline_yhat: number }[];
  recent_activities: {
    id: number;
    warehouse_name: string;
    sku: string;
    product_name: string;
    movement_type: string;
    quantity_delta: number;
    quantity_after: number;
    reference: string;
    created_at: string;
  }[];
  operational_insights: { level: 'critical' | 'warning' | 'info' | 'success'; title: string; detail: string }[];
  actionable_recommendations: ActionableRecommendation[];
  upcoming_deliveries: UpcomingDelivery[];
  rack_health_counts: {
    healthy: number;
    low_soon: number;
    running_out: number;
    overstocked: number;
    inactive: number;
  };
  auto_refresh_active: boolean;
  is_demo_dataset: boolean;
  finance_summary?: FinanceOverview;
  open_anomalies?: { id: number; category: string; severity: string; title: string; explanation: string; detected_at: string }[];
  pending_approvals?: ApprovalRequestItem[];
  prepared_po_drafts_count?: number;
  prepared_po_drafts?: {
    id: number;
    draft_number: string;
    sku: string;
    product_name: string;
    warehouse_name: string;
    quantity: number;
    total_cost: number;
    reason: string;
  }[];
  autopilot?: AutopilotOverview;
  activity_timeline?: { id: number; actor: string; action: string; summary: string; created_at: string }[];
  recent_workflows?: { id: number; workflow_name: string; status: string; summary: string; started_at: string }[];
}

export interface MLOverview {
  hardware?: {
    gpu_available: boolean;
    device: string;
    device_name: string;
    torch_version: string | null;
    prophet_note: string;
  };
  dataset: {
    total_demand_rows: number;
    start_date: string | null;
    end_date: string | null;
    total_products: number;
    demand_sources?: Record<string, number>;
    snapshot_sources?: Record<string, number>;
  };
  summary: {
    trained_count: number;
    insufficient_count: number;
    untrained_count: number;
    avg_prophet_mae: number | null;
    avg_prophet_rmse: number | null;
    avg_prophet_wape: number | null;
    avg_baseline_mae: number | null;
    avg_baseline_rmse: number | null;
    avg_baseline_wape: number | null;
  };
  products: {
    product_id: number;
    sku: string;
    name: string;
    category: string;
    history_days: number;
    model_type?: string;
    model_status: string;
    mae: number | null;
    rmse: number | null;
    wape: number | null;
    baseline_wape: number | null;
    trend_direction: string;
    trained_at: string | null;
    warning_message: string | null;
  }[];
  recent_jobs: {
    id: string;
    status: string;
    total_products: number;
    completed_products: number;
    failed_products: number;
    message: string;
    started_at: string;
    finished_at: string | null;
  }[];
}

export interface ProductForecast {
  product_id: number;
  sku: string;
  product_name: string;
  category: string;
  model_status: string;
  model_type: string;
  trained_at: string | null;
  train_rows: number;
  test_rows: number;
  mae: number | null;
  rmse: number | null;
  wape: number | null;
  baseline_mae: number | null;
  baseline_rmse: number | null;
  baseline_wape: number | null;
  trend_direction: string;
  trend_slope: number;
  forecast_7d_total: number;
  forecast_30d_total: number;
  baseline_7d_total: number;
  baseline_30d_total: number;
  warning_message: string | null;
  points: {
    date: string;
    kind: 'test_eval' | 'forecast';
    actual: number | null;
    yhat: number;
    yhat_lower: number;
    yhat_upper: number;
    baseline_yhat: number | null;
  }[];
}

export interface CopilotConfig {
  api_endpoint: string;
  model: string;
  has_api_key: boolean;
  masked_key: string;
}

export interface CopilotReply {
  answer: string;
  mode: 'external_llm' | 'local_grounded_fallback';
  model_used: string;
  context_summary: {
    skus_monitored: number;
    trained_models: number;
    critical_stockouts: number;
  };
  proposed_action?: {
    type: string;
    label: string;
    budget_limit?: number;
    workflow?: Record<string, unknown>;
  } | null;
  cards?: {
    title: string;
    subtitle: string;
    badge: string;
    badge_color: string;
    navigate_tab: NavTab;
  }[];
  navigate_to?: NavTab | null;
}

export interface AutopilotConfig {
  id: number;
  enabled: boolean;
  objective: 'prevent_stockouts' | 'conserve_cash' | 'balanced';
  max_cycle_budget: number;
  interval_minutes: number;
  auto_stage_po: boolean;
  auto_stage_transfers: boolean;
  require_approval: boolean;
  last_run_at: string | null;
}

export interface AutopilotDecision {
  id: number;
  decision_type: string;
  title: string;
  explanation: string;
  expected_consequence: string;
  model_provenance: string;
  confidence_pct: number;
  estimated_cost: number;
  status: string;
  approval_request_id: number | null;
  created_at: string;
}

export interface AutopilotOverview {
  config: AutopilotConfig;
  model_provenance: string;
  confidence_pct: number;
  fallback_active: boolean;
  decisions: AutopilotDecision[];
}

export interface StrategyBacktestReport {
  days: number;
  skus_evaluated: number;
  cycle_budget: number;
  provenance_note: string;
  strategies: {
    strategy_id: string;
    strategy_label: string;
    stockout_events: number;
    stockout_frequency_pct: number;
    unmet_demand_units: number;
    inventory_availability_pct: number;
    total_purchasing_spend: number;
    avg_excess_inventory_units: number;
    simulated_realized_profit: number;
  }[];
}

export interface SystemStatus {
  initialized: boolean;
  warehouse_count: number;
  product_count: number;
  is_demo_mode: boolean;
  trained_models_count: number;
  hardware: {
    gpu_available: boolean;
    device: string;
    device_name: string;
    torch_version: string | null;
  };
}

export interface SystemDiagnostics {
  status: string;
  hardware: {
    gpu_available: boolean;
    device: string;
    device_name: string;
    torch_version: string | null;
    prophet_note: string;
  };
  database: {
    path: string;
    size_kb: number;
    warehouses: number;
    suppliers: number;
    products: number;
    inventory_slots: number;
    stock_movements: number;
    demand_history_rows: number;
    orders: number;
    model_runs: number;
    workflows?: number;
    financial_transactions?: number;
  };
  artifacts: {
    models_dir: string;
    file_count: number;
    total_size_kb: number;
    last_trained_at: string | null;
    last_model_type: string | null;
    risk_model_f1?: number | null;
    anomaly_model_f1?: number | null;
  };
  active_jobs: number;
}
