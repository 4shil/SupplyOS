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

  // Apron, slab, back & side walls
  add(siteKey, [0, -0.25, 0], [MAP_HALF_SIZE * 2, 0.5, MAP_HALF_SIZE * 2], '#26333a', flat);
  add(siteKey, [0, 0.04, -12], [54, 0.08, 44], '#4e5c63', flat);
  add(siteKey, [0, 3.2, -34], [55, 6.4, 0.55], '#334149');
  add(siteKey, [-27.5, 1.15, -12], [0.55, 2.3, 44], '#394850');
  add(siteKey, [27.5, 1.15, -12], [0.55, 2.3, 44], '#394850');
  add(siteKey, [0, 0.12, DOCK_Z], [55, 0.24, 0.55], '#8a928a', flat);

  // Loading docks
  for (const dock of layout.site.docks) {
    const key = `dock:${layout.site.id}:${dock.dock_number}`;
    const origin: Vec3 = [dockX(dock.dock_number), 0, DOCK_Z];
    const box = (pos: Vec3, size: Vec3, color: string, options?: Partial<ScenePart>) =>
      add(key, at(origin, pos), size, color, options);
    const active = dock.status === 'occupied';

    box([0, 2.7, 0], [5.7, 5.4, 0.55], '#2f3d46');
    box([0, 2.15, 0.32], [4.2, 4.3, 0.1], active ? '#152226' : '#44535a');
    for (const y of [0.8, 1.5, 2.2, 2.9, 3.6]) {
      box([0, y, 0.41], [4.1, 0.035, 0.03], '#5c6970');
    }
    box([0, 0.25, 0.8], [4.7, 0.5, 1.5], '#525d62');
    for (const x of [-2.4, 2.4]) {
      box([x, 2.2, 0.4], [0.16, 4.4, 0.25], active ? '#ffb43c' : '#1e2a31');
      box([x, 0.7, 1.4], [0.2, 1.4, 0.2], '#df9f3c');
    }
    box([2.65, 3.6, 0.45], [0.18, 0.32, 0.14], active ? '#ffb43c' : '#3c9f71', {
      emissive: active ? '#ffb43c' : '#3c9f71',
    });
    box([0, 4.85, 0.4], [1.1, 0.45, 0.15], '#152128');

