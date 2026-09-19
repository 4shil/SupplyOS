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

interface SupplyState {
  activeTab: NavTab;
  activeWarehouseId: number | null;
  warehouseViewMode: WarehouseViewMode;
  sites: SceneSite[];
  selected: SelectedEntity | null;
  rackColorFilter: RackColor | 'all';
  loadingScene: boolean;
  sceneError: string | null;
  dataVersion: number;
  systemStatus: SystemStatus | null;
  showOnboarding: boolean;
  showCopilot: boolean;
  warehouseFocusProductId: number | null;
  quickStockModal: { mode: 'add' | 'remove'; productId?: number; warehouseId?: number } | null;
  quickOrderModal: PrefilledOrderRequest | { mode: 'blank' } | null;

  setActiveTab: (tab: NavTab) => void;
  setActiveWarehouseId: (id: number | null) => void;
  setWarehouseViewMode: (mode: WarehouseViewMode) => void;
  setSelected: (sel: SelectedEntity | null) => void;
  setRackColorFilter: (color: RackColor | 'all') => void;
  setShowOnboarding: (open: boolean) => void;
  setShowCopilot: (open: boolean) => void;
  setWarehouseFocusProductId: (id: number | null) => void;
  openQuickStock: (mode: 'add' | 'remove', productId?: number, warehouseId?: number) => void;
  closeQuickStock: () => void;
  openQuickOrder: (req?: PrefilledOrderRequest) => void;
  closeQuickOrder: () => void;
  fetchScene: () => Promise<void>;
  fetchSystemStatus: () => Promise<void>;
  bumpDataVersion: () => void;
}

