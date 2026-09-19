import { Euler, Matrix4, Quaternion, Vector3 } from 'three';
import type { RackColor, SceneRack, WarehouseViewMode } from '../api/types';
import { DOCK_Z, MAP_HALF_SIZE, dockX, rackPosition, type SiteLayout } from './layout';

export type Vec3 = [number, number, number];

export interface ScenePart {
  key: string;
  rackKey?: string;
  position: Vec3;
  size: Vec3;
  kind: 'box' | 'wheel';
  color: string;
  emissive?: string;
  castShadow: boolean;
}

export interface GeometryLayout {
  parts: ScenePart[];
  labels: { key: string; number: number; position: Vec3 }[];
}

export const RACK_HEX: Record<RackColor, { frame: string; beacon: string; carton: string }> = {
  green: { frame: '#2da86b', beacon: '#22c55e', carton: '#6fb38a' },
  yellow: { frame: '#e5a024', beacon: '#f59e0b', carton: '#d6a456' },
  red: { frame: '#dc4a4a', beacon: '#ef4444', carton: '#c96f6b' },
  blue: { frame: '#3b82f6', beacon: '#3b82f6', carton: '#6c9cd9' },
  grey: { frame: '#55636e', beacon: '#64748b', carton: '#5a656d' },
};

export function resolveRackColorForMode(rack: SceneRack, mode: WarehouseViewMode): RackColor {
  const items = rack.items;
  if (!items.length || rack.total_units <= 0) return 'grey';

  if (mode === 'current_inventory') return rack.rack_color;

  if (mode === 'predicted_shortages') {
    const maxProb = Math.max(...items.map(i => i.stockout_probability ?? 0));
    if (maxProb >= 65 || rack.rack_color === 'red') return 'red';
    if (maxProb >= 30 || rack.rack_color === 'yellow') return 'yellow';
    return 'green';
  }

  if (mode === 'overstock_risk') {
    return rack.rack_color === 'blue' ? 'blue' : 'green';
  }

  if (mode === 'demand_intensity') {
    const tot30 = items.reduce((acc, i) => acc + (i.historical_30d_demand || 0), 0);
    if (tot30 >= 550) return 'red';
    if (tot30 >= 300) return 'yellow';
    return 'blue';
  }

  if (mode === 'inventory_value') {
    const val = items.reduce((acc, i) => acc + (i.inventory_value || 0), 0);
    if (val >= 75000) return 'blue';
    if (val >= 25000) return 'green';
    return 'yellow';
  }

  // recommended_movements
  const recQty = items.reduce((acc, i) => acc + (i.recommended_reorder_qty || 0), 0);
  if (recQty >= 120) return 'red';
  if (recQty > 0) return 'yellow';
  if (rack.rack_color === 'blue') return 'blue';
  return 'green';
}

export function buildWarehouseGeometry(
  layout: SiteLayout,
  siteKey: string,
  colorFilter: RackColor | 'all',
  viewMode: WarehouseViewMode = 'current_inventory',
): GeometryLayout {
  const parts: ScenePart[] = [];
  const add = (key: string, position: Vec3, size: Vec3, color: string, options: Partial<ScenePart> = {}) => {
    parts.push({ key, position, size, color, kind: 'box', castShadow: true, ...options });
  };
  const at = (origin: Vec3, local: Vec3): Vec3 => [origin[0] + local[0], origin[1] + local[1], origin[2] + local[2]];
  const wheel = (key: string, position: Vec3, radius: number) =>
    add(key, position, [radius * 2, 0.3, radius * 2], '#141c22', { kind: 'wheel' });
  const flat = { castShadow: false };

