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

