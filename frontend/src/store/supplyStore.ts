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

export const useSupplyStore = create<SupplyState>((set, get) => ({
  activeTab: 'overview',
  activeWarehouseId: null,
  warehouseViewMode: 'current_inventory',
  sites: [],
  selected: null,
  rackColorFilter: 'all',
  loadingScene: false,
  sceneError: null,
  dataVersion: 0,
  systemStatus: null,
  showOnboarding: false,
  showCopilot: false,
  warehouseFocusProductId: null,
  quickStockModal: null,
  quickOrderModal: null,

  setActiveTab: activeTab => set({ activeTab }),
  setActiveWarehouseId: activeWarehouseId => set({ activeWarehouseId, selected: null }),
  setWarehouseViewMode: warehouseViewMode => set({ warehouseViewMode }),
  setSelected: selected => set({ selected }),
  setRackColorFilter: rackColorFilter => set({ rackColorFilter }),
  setShowOnboarding: showOnboarding => set({ showOnboarding }),
  setShowCopilot: showCopilot => set({ showCopilot }),
  setWarehouseFocusProductId: warehouseFocusProductId => set({ warehouseFocusProductId }),

  openQuickStock: (mode, productId, warehouseId) => set({ quickStockModal: { mode, productId, warehouseId } }),
  closeQuickStock: () => set({ quickStockModal: null }),
  openQuickOrder: req => set({ quickOrderModal: req ?? { mode: 'blank' } }),
  closeQuickOrder: () => set({ quickOrderModal: null }),

  fetchScene: async () => {
    set({ loadingScene: true, sceneError: null });
    try {
      const res = await api.getScene();
      const currentWh = get().activeWarehouseId;
      const nextWh = currentWh ?? res.sites[0]?.id ?? null;
      set({ sites: res.sites, activeWarehouseId: nextWh, loadingScene: false });
    } catch (err) {
      set({
        loadingScene: false,
        sceneError: err instanceof Error ? err.message : 'Failed to load warehouse layout',
      });
    }
  },

  fetchSystemStatus: async () => {
    try {
      const status = await api.getSystemStatus();
      set({ systemStatus: status, showOnboarding: !status.initialized });
    } catch {
      // ignore
    }
  },

  bumpDataVersion: () => {
    set(state => ({ dataVersion: state.dataVersion + 1 }));
    void get().fetchScene();
    void get().fetchSystemStatus();
  },
}));
