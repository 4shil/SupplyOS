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
