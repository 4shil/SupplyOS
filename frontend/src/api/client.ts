import type {
  AnomalyAlert,
  ApprovalRequestItem,
  AutopilotConfig,
  AutopilotOverview,
  CopilotConfig,
  CopilotReply,
  DashboardOverview,
  FinanceOverview,
  FinancialTransaction,
  InventoryItem,
  MLOverview,
  OptimizationPlan,
  Order,
  ProductForecast,
  PurchaseOrderDraft,
  SceneSite,
  StockMovement,
  StockRisk,
  StrategyBacktestReport,
  Supplier,
  SystemDiagnostics,
  SystemStatus,
  Warehouse,
  WorkflowDef,
  WorkflowExecution,
} from './types';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

const jsonHeaders = { 'Content-Type': 'application/json' };

export const api = {
  getAuthStatus: () => request<{ auth_required: boolean; authenticated: boolean }>('/api/auth/status'),
  loginAuth: (passcode: string) =>
    request<{ authenticated: boolean; token: string }>('/api/auth/login', {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({ passcode }),
    }),
  logoutAuth: () => request<{ authenticated: boolean }>('/api/auth/logout', { method: 'POST' }),
  getWarehouses: () => request<Warehouse[]>('/api/warehouses'),
  getScene: () => request<{ sites: SceneSite[] }>('/api/warehouses/scene'),
  getDashboard: (warehouseId?: number | null) =>
    request<DashboardOverview>(warehouseId ? `/api/dashboard/overview?warehouse_id=${warehouseId}` : '/api/dashboard/overview'),

  getInventory: (params?: { warehouseId?: number | null; category?: string; statusColor?: string; search?: string }) => {
    const q = new URLSearchParams();
    if (params?.warehouseId) q.set('warehouse_id', String(params.warehouseId));
    if (params?.category && params.category !== 'all') q.set('category', params.category);
    if (params?.statusColor && params.statusColor !== 'all') q.set('status_color', params.statusColor);
    if (params?.search) q.set('search', params.search);
    const qs = q.toString();
    return request<InventoryItem[]>(`/api/inventory${qs ? `?${qs}` : ''}`);
  },
  getSuppliers: () => request<Supplier[]>('/api/inventory/suppliers'),
  createProduct: (payload: Record<string, unknown>) =>
    request<{ id: number; sku: string; name: string }>('/api/inventory/products', {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify(payload),
    }),
  updateProduct: (productId: number, payload: Record<string, unknown>) =>
    request<{ id: number; sku: string; name: string }>(`/api/inventory/products/${productId}`, {
      method: 'PATCH',
      headers: jsonHeaders,
      body: JSON.stringify(payload),
    }),
  deleteProduct: (productId: number) =>
    request<{ deleted: boolean; archived?: boolean; product_id?: number }>(`/api/inventory/products/${productId}`, { method: 'DELETE' }),
  adjustStock: (productId: number, payload: { warehouse_id: number; delta: number; reference: string; notes: string }) =>
    request(`/api/inventory/products/${productId}/adjust`, {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify(payload),
    }),
  getMovements: (warehouseId?: number | null) =>
    request<StockMovement[]>(warehouseId ? `/api/inventory/movements?warehouse_id=${warehouseId}` : '/api/inventory/movements'),
  importInventoryCsv: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{ created: number; updated: number }>('/api/inventory/import.csv', { method: 'POST', body: fd });
  },

  getOrders: (params?: { warehouseId?: number | null; direction?: string; status?: string }) => {
    const q = new URLSearchParams();
    if (params?.warehouseId) q.set('warehouse_id', String(params.warehouseId));
    if (params?.direction && params.direction !== 'all') q.set('direction', params.direction);
    if (params?.status && params.status !== 'all') q.set('status', params.status);
    const qs = q.toString();
    return request<Order[]>(`/api/orders${qs ? `?${qs}` : ''}`);
  },
  createOrder: (payload: Record<string, unknown>) =>
    request<Order>('/api/orders', { method: 'POST', headers: jsonHeaders, body: JSON.stringify(payload) }),
  updateOrderStatus: (orderId: number, status: string, shipmentStatus?: string) =>
    request<Order>(`/api/orders/${orderId}/status`, {
      method: 'PATCH',
      headers: jsonHeaders,
      body: JSON.stringify({ status, shipment_status: shipmentStatus }),
    }),

  // SupplyFinance
  getFinanceOverview: (warehouseId?: number | null) =>
    request<FinanceOverview>(warehouseId ? `/api/finance/overview?warehouse_id=${warehouseId}` : '/api/finance/overview'),
  setBudget: (payload: { name: string; total_budget: number; period_type?: string }) =>
    request('/api/finance/budget', { method: 'POST', headers: jsonHeaders, body: JSON.stringify(payload) }),
  getTransactions: (txType = 'all') =>
    request<FinancialTransaction[]>(`/api/finance/transactions?tx_type=${txType}`),
  createTransaction: (payload: Record<string, unknown>) =>
    request('/api/finance/transactions', { method: 'POST', headers: jsonHeaders, body: JSON.stringify(payload) }),
  getProfitability: () =>
    request<
      {
        product_id: number;
        sku: string;
        name: string;
        category: string;
        unit_cost: number;
        selling_price: number;
        unit_margin: number;
        margin_pct: number;
        stock_units: number;
        stock_cost_value: number;
        stock_retail_value: number;
      }[]
    >('/api/finance/profitability'),
  getPoDrafts: (status = 'all') => request<PurchaseOrderDraft[]>(`/api/finance/po-drafts?status=${status}`),
  importFinanceCsv: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{ imported: number }>('/api/finance/import.csv', { method: 'POST', body: fd });
  },

  // SupplyBrain ML & Optimization
  getMLOverview: () => request<MLOverview>('/api/ml/overview'),
  trainModels: (productIds?: number[], modelType: 'prophet' | 'pytorch_gpu' = 'prophet') =>
    request<{ job_id: string; status: string; model_type: string; total_products: number; message: string }>('/api/ml/train', {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({ product_ids: productIds ?? null, model_type: modelType }),
    }),
  getTrainingJob: (jobId: string) =>
    request<{ id: string; status: string; total_products: number; completed_products: number; failed_products: number; message: string }>(`/api/ml/jobs/${jobId}`),
  getProductForecast: (productId: number) => request<ProductForecast>(`/api/ml/products/${productId}/forecast`),
  getProductModelHistory: (productId: number) =>
    request<{ id: number; model_type: string; status: string; mae: number | null; rmse: number | null; wape: number | null; baseline_wape: number | null; trend_direction: string; trained_at: string }[]>(
      `/api/ml/products/${productId}/history`,
    ),
  getStockRisks: (warehouseId?: number | null) =>
    request<StockRisk[]>(warehouseId ? `/api/ml/risks?warehouse_id=${warehouseId}` : '/api/ml/risks'),
  getForecastWinners: () => request<{ prophet_wins: number; baseline_wins: number; total: number }>('/api/ml/forecast-winners'),
  trainRiskClassifier: () =>
    request<{
      id: number;
      status: string;
      train_rows: number;
      test_rows: number;
      precision: number | null;
      recall: number | null;
      f1: number | null;
      pr_auc: number | null;
      feature_importances: Record<string, number>;
      warning_message: string | null;
    }>('/api/ml/risk/train', { method: 'POST' }),
  getRiskSummary: () =>
    request<{
      latest_run: {
        id: number;
        status: string;
        train_rows: number;
        test_rows: number;
        precision: number | null;
        recall: number | null;
        f1: number | null;
        pr_auc: number | null;
        feature_importances: Record<string, number>;
        warning_message: string | null;
        trained_at: string;
      } | null;
    }>('/api/ml/risk/summary'),
  scanAnomalies: () =>
    request<{ samples_evaluated: number; anomalies_flagged: number; benchmark_precision: number; benchmark_recall: number; benchmark_f1: number; alerts: AnomalyAlert[] }>(
      '/api/ml/anomalies/scan',
      { method: 'POST' },
    ),
  getAnomalies: (status = 'open') =>
    request<{
      benchmark: { samples_evaluated: number; anomalies_flagged: number; precision: number; recall: number; f1: number; trained_at: string } | null;
      alerts: AnomalyAlert[];
    }>(`/api/ml/anomalies?status=${status}`),
  resolveAnomaly: (alertId: number, status = 'reviewed') =>
    request(`/api/ml/anomalies/${alertId}/resolve?status=${status}`, { method: 'POST' }),
  optimizePurchasing: (budgetLimit?: number | null, warehouseId?: number | null) => {
    const q = new URLSearchParams();
    if (budgetLimit != null) q.set('budget_limit', String(budgetLimit));
    if (warehouseId != null) q.set('warehouse_id', String(warehouseId));
    const qs = q.toString();
    return request<OptimizationPlan>(`/api/ml/optimize${qs ? `?${qs}` : ''}`);
  },
  getStrategyComparison: (days = 60, cycleBudget = 55000) =>
    request<StrategyBacktestReport>(`/api/ml/strategy-comparison?days=${days}&cycle_budget=${cycleBudget}`),
  importDemandCsv: (file: File, replaceExisting = false) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{ imported_rows: number; products_updated: number }>(`/api/ml/demand/import.csv?replace_existing=${replaceExisting}`, { method: 'POST', body: fd });
  },

  // SupplyFlow Automations
  getNodeCatalog: () => request<{ type: string; category: string; label: string; description: string }[]>('/api/workflows/node-catalog'),
  getWorkflows: () => request<WorkflowDef[]>('/api/workflows'),
  createWorkflow: (payload: Record<string, unknown>) =>
    request<WorkflowDef>('/api/workflows', { method: 'POST', headers: jsonHeaders, body: JSON.stringify(payload) }),
  updateWorkflow: (workflowId: number, payload: Record<string, unknown>) =>
    request<WorkflowDef>(`/api/workflows/${workflowId}`, { method: 'PUT', headers: jsonHeaders, body: JSON.stringify(payload) }),
  duplicateWorkflow: (workflowId: number) =>
    request<WorkflowDef>(`/api/workflows/${workflowId}/duplicate`, { method: 'POST' }),
  toggleWorkflow: (workflowId: number) =>
    request<{ id: number; is_active: boolean }>(`/api/workflows/${workflowId}/toggle`, { method: 'POST' }),
  executeWorkflow: (workflowId: number, triggerSource = 'manual') =>
    request<WorkflowExecution>(`/api/workflows/${workflowId}/execute`, {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({ trigger_source: triggerSource }),
    }),
  getExecutions: (workflowId?: number) =>
    request<WorkflowExecution[]>(workflowId ? `/api/workflows/executions?workflow_id=${workflowId}` : '/api/workflows/executions'),
  cancelExecution: (executionId: number) =>
    request<WorkflowExecution>(`/api/workflows/executions/${executionId}/cancel`, { method: 'POST' }),
  pauseExecution: (executionId: number) =>
    request<WorkflowExecution>(`/api/workflows/executions/${executionId}/pause`, { method: 'POST' }),
  resumeExecution: (executionId: number) =>
    request<WorkflowExecution>(`/api/workflows/executions/${executionId}/resume`, { method: 'POST' }),
  getApprovals: (status = 'pending') => request<ApprovalRequestItem[]>(`/api/workflows/approvals?status=${status}`),
  decideApproval: (approvalId: number, approve: boolean) =>
    request<{ id: number; status: string; title: string }>(`/api/workflows/approvals/${approvalId}/decide`, {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({ approve }),
    }),

  // Autopilot
  getAutopilot: () => request<AutopilotOverview>('/api/autopilot'),
  updateAutopilotConfig: (payload: Partial<AutopilotConfig>) =>
    request<AutopilotConfig>('/api/autopilot/config', { method: 'PUT', headers: jsonHeaders, body: JSON.stringify(payload) }),
  runAutopilot: () =>
    request<{
      trigger_source: string;
      decisions_created: number;
      effective_budget: number;
      at_risk_skus: number;
      anomalies_flagged: number;
      model_provenance: string;
      confidence_pct: number;
      fallback_active: boolean;
    }>('/api/autopilot/run', { method: 'POST' }),
  dismissAutopilotDecision: (id: number) =>
    request<{ id: number; status: string }>(`/api/autopilot/decisions/${id}/dismiss`, { method: 'POST' }),

  // Copilot
  getCopilotConfig: () => request<CopilotConfig>('/api/copilot/config'),
  saveCopilotConfig: (payload: { api_endpoint: string; api_key?: string; model: string }) =>
    request<CopilotConfig>('/api/copilot/config', { method: 'PUT', headers: jsonHeaders, body: JSON.stringify(payload) }),
  queryCopilot: (
    question: string,
    warehouseId?: number | null,
    opts?: { pageContext?: string; history?: { role: 'user' | 'assistant'; content: string }[] },
  ) =>
    request<CopilotReply>('/api/copilot/query', {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({
        question,
        warehouse_id: warehouseId ?? null,
        page_context: opts?.pageContext ?? null,
        history: opts?.history ?? [],
      }),
    }),

  // System, Onboarding, Simulator, Mandatory E2E
  getSystemStatus: () => request<SystemStatus>('/api/system/status'),
  getSystemDiagnostics: () => request<SystemDiagnostics>('/api/system/diagnostics'),
  onboardingCreateWarehouse: (payload: { name: string; city: string; country: string; capacity_units: number }) =>
    request<{ id: number; code: string; name: string }>('/api/system/onboarding/warehouse', {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify(payload),
    }),
  loadDemoMode: (reset = true) =>
    request<{ loaded: boolean }>(`/api/system/demo/load?reset=${reset}`, { method: 'POST' }),
  freshStart: () => request<{ cleared: boolean }>('/api/system/fresh-start', { method: 'POST' }),
  runSimulation: (payload: { scenario: string; magnitude_pct: number; budget_override?: number | null; product_id?: number | null }) =>
    request<{
      isolated_simulation: boolean;
      scenario: string;
      simulated_budget: number;
      baseline_budget: number;
      alerts: string[];
      affected_racks: { warehouse: string; rack: string; from: string; to: string }[];
      workflow_reaction: string;
      optimized_plan: {
        recommended_count: number;
        deferred_count: number;
        total_recommended_cost: number;
        remaining_budget: number;
        top_items: { sku: string; product_name: string; optimized_qty: number; estimated_cost: number; stockout_probability: number }[];
      };
    }>('/api/system/simulate', { method: 'POST', headers: jsonHeaders, body: JSON.stringify(payload) }),
  runMandatoryE2EScenario: () =>
    request<{
      scenario: string;
      isolated_sandbox?: boolean;
      steps_completed: number;
      awaiting_manager_approval: boolean;
      approval_request_id: number | null;
      approval_title: string | null;
      workflow_execution_id: number;
      workflow_status: string;
      product_sku: string;
      forecast_30d_status: string;
      risk_model_f1: number | null;
      anomalies_flagged: number;
      affected_racks?: { warehouse: string; rack: string; color: string; sku: string }[];
      available_budget: number;
      unconstrained_needed: number;
      budget_shortfall: number;
      next_step: string;
    }>('/api/system/demo/e2e-scenario', { method: 'POST' }),
  approveMandatoryE2EScenario: (approvalId?: number | null) =>
    request<{
      isolated_sandbox: boolean;
      steps_completed: number;
      approval_status: string;
      orders_created: number;
      remaining_sandbox_budget: number;
      workflow_status: string;
      workflow_summary: string;
    }>(approvalId ? `/api/system/demo/e2e-scenario/approve?approval_id=${approvalId}` : '/api/system/demo/e2e-scenario/approve', {
      method: 'POST',
    }),
};
