import { useCallback, useEffect, useMemo, useState } from 'react';
import { Box, ChevronDown, ChevronUp, List, Minus, Plus, RefreshCw, Search, ShieldCheck, ShoppingCart, X } from 'lucide-react';
import { api } from '../api/client';
import type { ProductForecast, PurchaseOrderDraft, RackColor, WarehouseViewMode } from '../api/types';
import { ForecastLineChart, type SeriesPoint } from '../components/Charts';
import { resolveRackColorForMode } from '../scene/geometry';
import { WarehouseScene } from '../scene/WarehouseScene';
import { useSupplyStore } from '../store/supplyStore';

const VIEW_MODES: { id: WarehouseViewMode; label: string; legend: { color: RackColor; hex: string; text: string }[] }[] = [
  {
    id: 'current_inventory',
    label: 'Current Inventory',
    legend: [
      { color: 'green', hex: '#22c55e', text: 'Healthy' },
      { color: 'yellow', hex: '#f59e0b', text: 'Low Soon' },
      { color: 'red', hex: '#ef4444', text: 'Running Out' },
      { color: 'blue', hex: '#3b82f6', text: 'Overstocked' },
      { color: 'grey', hex: '#64748b', text: 'Empty' },
    ],
  },
  {
    id: 'predicted_shortages',
    label: 'Predicted Stock Shortages',
    legend: [
      { color: 'red', hex: '#ef4444', text: 'High Risk (>=65%)' },
      { color: 'yellow', hex: '#f59e0b', text: 'Medium Risk (30-64%)' },
      { color: 'green', hex: '#22c55e', text: 'Low Risk (<30%)' },
      { color: 'grey', hex: '#64748b', text: 'Empty' },
    ],
  },
  {
    id: 'overstock_risk',
    label: 'Overstock Risk',
    legend: [
      { color: 'blue', hex: '#3b82f6', text: 'Excess Capital' },
      { color: 'green', hex: '#22c55e', text: 'Balanced' },
      { color: 'grey', hex: '#64748b', text: 'Empty' },
    ],
  },
  {
    id: 'demand_intensity',
    label: 'Demand Intensity',
    legend: [
      { color: 'red', hex: '#ef4444', text: 'High Velocity' },
      { color: 'yellow', hex: '#f59e0b', text: 'Moderate' },
      { color: 'blue', hex: '#3b82f6', text: 'Slow Moving' },
      { color: 'grey', hex: '#64748b', text: 'Empty' },
    ],
  },
  {
    id: 'inventory_value',
    label: 'Inventory Value',
    legend: [
      { color: 'blue', hex: '#3b82f6', text: 'High Value (>=₹75k)' },
      { color: 'green', hex: '#22c55e', text: 'Mid Value (₹25k-75k)' },
      { color: 'yellow', hex: '#f59e0b', text: 'Low Value (<₹25k)' },
      { color: 'grey', hex: '#64748b', text: 'Empty' },
    ],
  },
  {
    id: 'recommended_movements',
    label: 'Recommended Stock Movements',
    legend: [
      { color: 'red', hex: '#ef4444', text: 'Urgent Restock' },
      { color: 'yellow', hex: '#f59e0b', text: 'Restock Suggested' },
      { color: 'blue', hex: '#3b82f6', text: 'Transfer Candidate' },
      { color: 'green', hex: '#22c55e', text: 'No Movement' },
    ],
  },
];

const PLAIN_STATUS: Record<RackColor, string> = {
  green: 'Healthy',
  yellow: 'Low Soon',
  red: 'Running Out Soon',
  blue: 'Overstocked',
  grey: 'Empty Shelf',
};

const COLOR_PRIORITY: Record<RackColor, number> = { red: 4, yellow: 3, blue: 2, green: 1, grey: 0 };

export function WarehousePage() {
  const {
    sites,
    activeWarehouseId,
    warehouseViewMode,
    selected,
    rackColorFilter,
    loadingScene,
    sceneError,
    setActiveWarehouseId,
    setWarehouseViewMode,
    setSelected,
    setRackColorFilter,
    fetchScene,
    openQuickStock,
    openQuickOrder,
    setActiveTab,
    warehouseFocusProductId,
    setWarehouseFocusProductId,
    dataVersion,
  } = useSupplyStore();

  const [renderMode, setRenderMode] = useState<'3d' | '2d'>('3d');
  const [showDetails, setShowDetails] = useState<Record<number, boolean>>({});
  const [searchText, setSearchText] = useState('');
  const [searchFocused, setSearchFocused] = useState(false);
  const [poDrafts, setPoDrafts] = useState<PurchaseOrderDraft[]>([]);
  const [forecastCache, setForecastCache] = useState<Record<number, ProductForecast>>({});

  useEffect(() => {
    if (!sites.length) void fetchScene();
  }, [sites.length, fetchScene]);

  useEffect(() => {
    void api
      .getPoDrafts('pending_approval')
      .then(setPoDrafts)
      .catch(() => setPoDrafts([]));
  }, [dataVersion]);

  useEffect(() => {
    if (!warehouseFocusProductId || sites.length === 0) return;
    for (const site of sites) {
      for (const rack of site.racks) {
        if (rack.items.some((it) => it.product_id === warehouseFocusProductId)) {
          setActiveWarehouseId(site.id);
          setSelected({
            kind: 'rack',
            siteId: site.id,
            aisle: rack.aisle,
            rack: rack.rack,
            rackKey: rack.rack_key,
          });
          setWarehouseFocusProductId(null);
          return;
        }
      }
    }
    setWarehouseFocusProductId(null);
  }, [warehouseFocusProductId, sites, setActiveWarehouseId, setSelected, setWarehouseFocusProductId]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSelected(null);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [setSelected]);

  const activeSite = useMemo(
    () => sites.find(s => s.id === activeWarehouseId) ?? sites[0] ?? null,
    [sites, activeWarehouseId],
  );

  const selectedKey = useMemo(() => {
    if (!selected) return null;
    if (selected.kind === 'site') return `site:${selected.siteId}`;
    if (selected.kind === 'rack') return selected.rackKey;
    if (selected.kind === 'dock') return `dock:${selected.siteId}:${selected.dockNumber}`;
    return `truck:${selected.siteId}:${selected.truckCode}`;
  }, [selected]);

  const onSelectKey = useCallback(
    (key: string) => {
      if (key.startsWith('site:')) setSelected({ kind: 'site', siteId: Number(key.slice(5)) });
      else if (key.startsWith('rack:')) {
        const parts = key.slice(5).split('/');
        setSelected({ kind: 'rack', siteId: Number(parts[0]), aisle: parts[1], rack: Number(parts[2]), rackKey: key });
      } else if (key.startsWith('dock:')) {
        const [, sid, dnum] = key.split(':');
        setSelected({ kind: 'dock', siteId: Number(sid), dockNumber: Number(dnum) });
      } else if (key.startsWith('truck:')) {
        const [, sid, code] = key.split(':');
        setSelected({ kind: 'truck', siteId: Number(sid), truckCode: code });
      }
    },
    [setSelected],
  );

  const inspectedSite = useMemo(
    () => (selected ? sites.find(s => s.id === selected.siteId) ?? null : null),
    [sites, selected],
  );

  const inspectedRack = useMemo(() => {
    if (!selected || selected.kind !== 'rack' || !inspectedSite) return null;
    const found = inspectedSite.racks.find(r => r.rack_key === selected.rackKey);
    if (!found) return null;
    return {
      ...found,
      effectiveColor: resolveRackColorForMode(found, warehouseViewMode),
      items: [...found.items].sort((a, b) => COLOR_PRIORITY[b.rack_color] - COLOR_PRIORITY[a.rack_color]),
    };
  }, [selected, inspectedSite, warehouseViewMode]);

  const inspectedRackProductIds = useMemo(
    () => (inspectedRack ? [...new Set(inspectedRack.items.map((it) => it.product_id))] : []),
    [inspectedRack],
  );

  useEffect(() => {
    if (inspectedRackProductIds.length === 0) return;
    for (const pid of inspectedRackProductIds) {
      if (!forecastCache[pid]) {
        void api
          .getProductForecast(pid)
          .then((fc) => setForecastCache((prev) => ({ ...prev, [pid]: fc })))
          .catch(() => {});
      }
    }
  }, [inspectedRackProductIds, forecastCache]);

  const searchHits = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    if (!q) return [];
    const hits: {
      siteId: number;
      siteName: string;
      rackKey: string;
      aisle: string;
      rack: number;
      sku: string;
      productName: string;
      available: number;
      rackColor: RackColor;
    }[] = [];
    for (const site of sites) {
      for (const rack of site.racks) {
        for (const it of rack.items) {
          if (it.sku.toLowerCase().includes(q) || it.name.toLowerCase().includes(q)) {
            hits.push({
              siteId: site.id,
              siteName: site.name,
              rackKey: rack.rack_key,
              aisle: rack.aisle,
              rack: rack.rack,
              sku: it.sku,
              productName: it.name,
              available: it.available_quantity,
              rackColor: it.rack_color,
            });
          }
        }
      }
    }
    return hits.slice(0, 8);
  }, [searchText, sites]);

