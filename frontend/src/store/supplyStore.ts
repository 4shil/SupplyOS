import { create } from 'zustand';
import { api } from '../api/client';
import type { NavTab, RackColor, SceneSite, SystemStatus, WarehouseViewMode } from '../api/types';

export type SelectedEntity =
  | { kind: 'site'; siteId: number }
  | { kind: 'rack'; siteId: number; aisle: string; rack: number; rackKey: string }
  | { kind: 'dock'; siteId: number; dockNumber: number }
  | { kind: 'truck'; siteId: number; truckCode: string };

export interface PrefilledOrderRequest {
  direction: 'inbound' | 'outbound';
  warehouseId: number;
  productId: number;
  productName: string;
  quantity: number;
  supplierName?: string;
}

