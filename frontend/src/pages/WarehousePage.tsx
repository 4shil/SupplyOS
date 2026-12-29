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

  const inspectedDock = useMemo(() => {
    if (!selected || selected.kind !== 'dock' || !inspectedSite) return null;
    return inspectedSite.docks.find(d => d.dock_number === selected.dockNumber) ?? null;
  }, [selected, inspectedSite]);

  const inspectedTruck = useMemo(() => {
    if (!selected || selected.kind !== 'truck' || !inspectedSite) return null;
    return inspectedSite.trucks.find(t => t.truck_code === selected.truckCode) ?? null;
  }, [selected, inspectedSite]);

  const activeLegend = useMemo(
    () => VIEW_MODES.find(m => m.id === warehouseViewMode)?.legend ?? VIEW_MODES[0].legend,
    [warehouseViewMode],
  );

  const filtered2DRacks = useMemo(() => {
    if (!activeSite) return [];
    return activeSite.racks
      .map(r => ({
        ...r,
        effectiveColor: resolveRackColorForMode(r, warehouseViewMode),
        items: [...r.items].sort((a, b) => COLOR_PRIORITY[b.rack_color] - COLOR_PRIORITY[a.rack_color]),
      }))
      .filter(r => rackColorFilter === 'all' || r.effectiveColor === rackColorFilter);
  }, [activeSite, rackColorFilter, warehouseViewMode]);

  const inspectorNode = selected && inspectedSite && (
    <aside className={renderMode === '3d' ? 'inspector-drawer' : 'inspector-docked'} aria-label="Shelf details">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: 11, color: '#4b5e42' }}>{inspectedSite.name}</span>
        <button type="button" className="btn btn-sm" aria-label="Close panel" onClick={() => setSelected(null)}>
          <X size={14} />
        </button>
      </div>

      {selected.kind === 'rack' && inspectedRack && (
        <>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <h2 style={{ margin: 0, fontSize: 18 }}>
              Aisle {inspectedRack.aisle} · Shelf {inspectedRack.rack}
            </h2>
            <span className={`badge badge-${inspectedRack.effectiveColor}`}>{PLAIN_STATUS[inspectedRack.effectiveColor]}</span>
          </div>

          {inspectedRack.items.length === 0 ? (
            <div className="notice-banner">This shelf is empty. Assign products from Inventory.</div>
          ) : (
            inspectedRack.items.map(item => {
              const open = !!showDetails[item.inventory_record_id];
              const stagedDrafts = poDrafts.filter(
                (d) => d.product_id === item.product_id && d.warehouse_id === inspectedSite.id,
              );
              const draftQty = stagedDrafts.reduce((acc, d) => acc + d.quantity, 0);
              const itemFc = forecastCache[item.product_id];
              const fcSeries: SeriesPoint[] = (itemFc?.points ?? []).map((p) => ({
                label: p.date.slice(5),
                actual: p.actual,
                yhat: p.yhat,
                yhatLower: p.yhat_lower,
                yhatUpper: p.yhat_upper,
                baseline: p.baseline_yhat,
              }));

              return (
                <div key={item.inventory_record_id} className="rack-item-card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                    <div>
                      <strong style={{ fontSize: 14 }}>{item.name}</strong>
                      <div style={{ fontSize: 11, color: '#4b5e42' }}>
                        {item.sku} · Available: <strong style={{ color: '#163300' }}>{item.available_quantity}</strong> units · Value:{' '}
                        <strong style={{ color: '#163300' }}>₹{item.inventory_value.toLocaleString()}</strong>
                      </div>
                    </div>
                    <span className={`badge badge-${item.rack_color}`}>{item.stockout_probability}% risk</span>
                  </div>

                  {stagedDrafts.length > 0 && (
                    <div
                      className="notice-banner notice-warn"
                      style={{ fontSize: 11.5, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}
                    >
                      <div>
                        <strong>Autopilot Draft Preview (+{draftQty} units):</strong> Shelf stock projects from{' '}
                        <strong>{item.available_quantity}</strong> to <strong>{item.available_quantity + draftQty}</strong> units once approved.
                      </div>
                      <button type="button" className="btn btn-sm btn-primary" onClick={() => setActiveTab('automations')}>
                        <ShieldCheck size={12} /> Review Approval
                      </button>
                    </div>
                  )}

                  <div className="notice-banner" style={{ fontSize: 12 }}>
                    <strong>{item.plain_headline ?? item.status_label}</strong>
                    <div style={{ marginTop: 3, fontSize: 11, color: '#4b5e42' }}>
                      {item.plain_explanation ?? item.recommended_action}
                    </div>
                  </div>

                  <div className="kv-grid">
                    <div className="kv-cell">
                      <span>Predicted 30d Demand</span>
                      <strong>{item.predicted_30d_demand} units</strong>
                    </div>
                    <div className="kv-cell">
                      <span>Est. Shortage Date</span>
                      <strong>{item.expected_stockout_date ?? 'Healthy (>180d)'}</strong>
                    </div>
                    <div className="kv-cell">
                      <span>Financial Impact</span>
                      <strong style={{ color: '#2e6f00' }}>₹{item.financial_impact.toLocaleString()}</strong>
                    </div>
                    <div className="kv-cell">
                      <span>Suggested Reorder</span>
                      <strong>{item.recommended_reorder_qty > 0 ? `${item.recommended_reorder_qty} units` : 'None'}</strong>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {item.recommended_reorder_qty > 0 && (
                      <button
                        type="button"
                        className="btn btn-sm btn-primary"
                        onClick={() =>
                          openQuickOrder({
                            direction: 'inbound',
                            warehouseId: inspectedSite.id,
                            productId: item.product_id,
                            productName: item.name,
                            quantity: item.recommended_reorder_qty,
                            supplierName: item.supplier_name,
                          })
                        }
                      >
                        <ShoppingCart size={12} /> Order {item.recommended_reorder_qty}
                      </button>
                    )}
                    <button type="button" className="btn btn-sm" onClick={() => openQuickStock('add', item.product_id, inspectedSite.id)}>
                      <Plus size={12} /> Add
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => openQuickStock('remove', item.product_id, inspectedSite.id)}>
                      <Minus size={12} /> Remove
                    </button>
                  </div>

                  <button
                    type="button"
                    style={{ background: 'transparent', border: 0, padding: 0, color: '#2e6f00', fontSize: 11, cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4, width: 'fit-content' }}
                    onClick={() => setShowDetails(p => ({ ...p, [item.inventory_record_id]: !open }))}
                  >
                    {open ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                    {open ? 'Hide extra details' : 'Show supplier & historical stats'}
                  </button>

                  {open && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                      <div className="kv-grid">
                        <div className="kv-cell"><span>Last 30d Sold</span><strong>{item.historical_30d_demand} units</strong></div>
                        <div className="kv-cell"><span>7d Forecast</span><strong>{item.predicted_7d_demand} units</strong></div>
                        <div className="kv-cell"><span>Supplier</span><strong>{item.supplier_name} ({item.lead_time_days}d)</strong></div>
                        <div className="kv-cell"><span>Unit Cost / Price</span><strong>₹{item.unit_cost} / ₹{item.selling_price}</strong></div>
                      </div>
                      {fcSeries.length > 0 && (
                        <div style={{ paddingTop: 4 }}>
                          <div style={{ fontSize: 11, color: '#4b5e42', marginBottom: 4 }}>
                            Demand Trajectory &amp; 30-Day Forecast ({itemFc?.model_type === 'pytorch_gpu' ? 'PyTorch GPU' : 'Prophet'})
                          </div>
                          <ForecastLineChart
                            data={fcSeries}
                            height={145}
                            showBaseline={false}
                            modelLabel="Forecast"
                          />
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </>
      )}

      {selected.kind === 'dock' && inspectedDock && (
        <>
          <h2 style={{ margin: 0, fontSize: 18 }}>Loading Bay {String(inspectedDock.dock_number).padStart(2, '0')}</h2>
          <span className={`badge ${inspectedDock.status === 'occupied' ? 'badge-yellow' : 'badge-green'}`}>
            {inspectedDock.status === 'occupied' ? 'Loading Active' : 'Available'}
          </span>
          {inspectedDock.shipment ? (
            <div className="rack-item-card">
              <strong>{inspectedDock.shipment.order_number}</strong>
              <div style={{ fontSize: 12, color: '#a8b7c0' }}>
                {inspectedDock.shipment.direction} · {inspectedDock.shipment.cargo_qty} units ({inspectedDock.shipment.weight_kg} kg)
              </div>
              <div style={{ fontSize: 11, color: '#4b5e42' }}>Destination: {inspectedDock.shipment.destination}</div>
            </div>
          ) : (
            <div className="notice-banner">This bay is free.</div>
          )}
        </>
      )}

      {selected.kind === 'truck' && inspectedTruck && (
        <>
          <h2 style={{ margin: 0, fontSize: 18 }}>Truck {inspectedTruck.truck_code}</h2>
          <div className="rack-item-card">
            <div style={{ fontSize: 12 }}>Cargo: <strong>{inspectedTruck.cargo_qty} units</strong> ({inspectedTruck.weight_kg} kg)</div>
            <div style={{ fontSize: 11, color: '#4b5e42' }}>Order: {inspectedTruck.order_number} · Bay {inspectedTruck.dock_number}</div>
          </div>
        </>
      )}

      {selected.kind === 'site' && (
        <>
          <h2 style={{ margin: 0, fontSize: 18 }}>{inspectedSite.name}</h2>
          <div className="kv-grid">
            <div className="kv-cell"><span>Location</span><strong>{inspectedSite.city}, {inspectedSite.country}</strong></div>
            <div className="kv-cell"><span>Space Used</span><strong>{inspectedSite.utilization_pct}%</strong></div>
            <div className="kv-cell"><span>Racks</span><strong>{inspectedSite.racks.length}</strong></div>
            <div className="kv-cell"><span>Trucks On-Site</span><strong>{inspectedSite.trucks.filter(t => t.on_site).length}</strong></div>
          </div>
        </>
      )}
    </aside>
  );

  return (
    <div className="warehouse-layout">
      <aside className="warehouse-sidebar" aria-label="Warehouse controls">
        <div className="warehouse-sidebar-section">
          <div className="warehouse-sidebar-label">Search</div>
          <div style={{ position: 'relative' }}>
            <div style={{ display: 'flex', alignItems: 'center', position: 'relative' }}>
              <Search size={14} style={{ position: 'absolute', left: 11, color: '#4b5e42', pointerEvents: 'none' }} />
              <input
                type="search"
                aria-label="Find product or SKU in 3D warehouse"
                placeholder="Locate SKU or product..."
                value={searchText}
                onFocus={() => setSearchFocused(true)}
                onBlur={() => setTimeout(() => setSearchFocused(false), 180)}
                onChange={(e) => {
                  setSearchText(e.target.value);
                  setSearchFocused(true);
                }}
                style={{ paddingLeft: 32, width: '100%', fontSize: 12.5, borderRadius: 9999 }}
              />
            </div>
            {searchFocused && searchHits.length > 0 && (
              <div className="search-results-dropdown">
                {searchHits.map((hit) => (
                  <button
                    key={`${hit.siteId}-${hit.rackKey}-${hit.sku}`}
                    type="button"
                    className="search-result-item"
                    onMouseDown={() => {
                      setActiveWarehouseId(hit.siteId);
                      setSelected({
                        kind: 'rack',
                        siteId: hit.siteId,
                        aisle: hit.aisle,
                        rack: hit.rack,
                        rackKey: hit.rackKey,
                      });
                      setSearchText(hit.sku);
                      setSearchFocused(false);
                    }}
                  >
                    <div>
                      <strong>{hit.sku}</strong> — {hit.productName}
                      <div style={{ fontSize: 10.5, color: '#4b5e42' }}>
                        {hit.siteName} · Aisle {hit.aisle}-{hit.rack}
                      </div>
                    </div>
                    <span className={`badge badge-${hit.rackColor}`}>{hit.available} u</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="warehouse-sidebar-section">
          <div className="warehouse-sidebar-label">Location</div>
          <select
            aria-label="Select warehouse"
            value={activeSite?.id ?? ''}
            onChange={e => setActiveWarehouseId(Number(e.target.value))}
            style={{ width: '100%' }}
          >
            {sites.map(s => (
              <option key={s.id} value={s.id}>{s.name} ({s.utilization_pct}% full)</option>
            ))}
          </select>
        </div>

        <div className="warehouse-sidebar-section">
          <div className="warehouse-sidebar-label">Visualization Mode</div>
          <select
            aria-label="Visualization mode"
            value={warehouseViewMode}
            onChange={e => {
              setWarehouseViewMode(e.target.value as WarehouseViewMode);
              setRackColorFilter('all');
            }}
            style={{ width: '100%' }}
          >
            {VIEW_MODES.map(m => (
              <option key={m.id} value={m.id}>{m.label}</option>
            ))}
          </select>
        </div>

        <div className="warehouse-sidebar-section">
          <div className="warehouse-sidebar-label">View</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
            <button type="button" className={`btn btn-sm ${renderMode === '3d' ? 'btn-primary' : ''}`} onClick={() => setRenderMode('3d')}>
              <Box size={13} /> 3D
            </button>
            <button type="button" className={`btn btn-sm ${renderMode === '2d' ? 'btn-primary' : ''}`} onClick={() => setRenderMode('2d')}>
              <List size={13} /> 2D List
            </button>
          </div>
          <button
            type="button"
            className="btn btn-sm"
            style={{ width: '100%', marginTop: 6 }}
            onClick={() => void fetchScene()}
            disabled={loadingScene}
          >
            <RefreshCw size={12} /> {loadingScene ? 'Syncing...' : 'Sync Scene'}
          </button>
        </div>

        <div className="warehouse-sidebar-section">
          <div className="warehouse-sidebar-label">Shelf Status Filter</div>
          <div className="warehouse-filter-list">
            <button
              type="button"
              className={`legend-chip warehouse-filter-item ${rackColorFilter === 'all' ? 'active' : ''}`}
              onClick={() => setRackColorFilter('all')}
            >
              All Shelves
            </button>
            {activeLegend.map(item => (
              <button
                key={`${item.color}-${item.text}`}
                type="button"
                className={`legend-chip warehouse-filter-item ${rackColorFilter === item.color ? 'active' : ''}`}
                onClick={() => setRackColorFilter(rackColorFilter === item.color ? 'all' : item.color)}
              >
                <span className="dot" style={{ background: item.hex }} />
                {item.text}
              </button>
            ))}
          </div>
        </div>
      </aside>

      <div className="scene-stage" style={{ display: 'flex', flexDirection: 'column' }}>
        {renderMode === '3d' ? (
          <div style={{ position: 'relative', flex: 1, minHeight: 0, display: 'flex' }}>
            <div style={{ flex: 1, minHeight: 0 }}>
              {sites.length > 0 ? (
                <WarehouseScene
                  sites={sites}
                  activeSiteId={activeSite?.id ?? null}
                  selectedKey={selectedKey}
                  colorFilter={rackColorFilter}
                  viewMode={warehouseViewMode}
                  onSelectKey={onSelectKey}
                />
              ) : (
                <div className="empty-state">{sceneError ? `Scene error: ${sceneError}` : 'Loading 3D warehouse...'}</div>
              )}
            </div>
            <div className="hud-bottom-left">
              Drag to pan · Scroll to zoom · Click any rack to inspect
            </div>
            {inspectorNode}
          </div>
        ) : (
          <div style={{ flex: 1, minHeight: 0, display: 'flex', gap: 16, padding: '16px 20px 20px', overflow: 'hidden', background: 'var(--bg-subtle)' }}>
            <div className="panel table-wrap" style={{ flex: 1, minWidth: 0, overflowY: 'auto' }}>
              <table>
                <thead>
                  <tr><th>Shelf</th><th>Products</th><th>Total Units</th><th>Mode Status</th><th>Top Notice</th><th>Action</th></tr>
                </thead>
                <tbody>
                  {filtered2DRacks.map(r => (
                    <tr
                      key={r.rack_key}
                      style={{ cursor: 'pointer' }}
                      onClick={() => {
                        if (activeSite) {
                          setSelected({ kind: 'rack', siteId: activeSite.id, aisle: r.aisle, rack: r.rack, rackKey: r.rack_key });
                        }
                      }}
                    >
                      <td style={{ whiteSpace: 'nowrap' }}><strong>Aisle {r.aisle} · Shelf {r.rack}</strong></td>
                      <td>{r.items.length === 0 ? <span style={{ color: '#4b5e42' }}>Empty</span> : r.items.map(i => `${i.name} (${i.available_quantity})`).join(', ')}</td>
                      <td>{r.total_units}</td>
                      <td><span className={`badge badge-${r.effectiveColor}`}>{PLAIN_STATUS[r.effectiveColor]}</span></td>
                      <td style={{ fontSize: 11.5, color: '#4b5e42' }}>{r.items[0]?.plain_headline ?? 'Empty shelf'}</td>
                      <td><button type="button" className="btn btn-sm">Inspect</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {inspectorNode}
          </div>
        )}
      </div>
    </div>
  );
}
