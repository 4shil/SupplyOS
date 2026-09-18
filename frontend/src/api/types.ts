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

