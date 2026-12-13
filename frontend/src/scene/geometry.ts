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

    // Yard lane markings
    for (const offset of [-2.8, 2.8]) {
      add(key, [origin[0] + offset, 0.035, 20], [0.06, 0.02, 19], '#9f824b', flat);
    }
    add(key, [origin[0], 0.035, 29.5], [5.6, 0.02, 0.06], '#9f824b', flat);
  }

  // Racks & inventory cartons color-coded by active visualization mode
  for (const rack of layout.site.racks) {
    const effectiveColor = resolveRackColorForMode(rack, viewMode);
    const dimOut = colorFilter !== 'all' && effectiveColor !== colorFilter;
    const palette = RACK_HEX[effectiveColor];
    const frameColor = dimOut ? '#333e45' : palette.frame;
    const origin = rackPosition(rack.aisle, rack.rack);
    const key = rack.rack_key;
    const box = (pos: Vec3, size: Vec3, color: string, options?: Partial<ScenePart>) =>
      add(key, at(origin, pos), size, color, options);

    // Uprights
    for (const x of [-2.1, 2.1]) {
      for (const z of [-1.5, 1.5]) {
        box([x, 3.1, z], [0.16, 6.2, 0.16], '#2d3b43');
      }
    }
    // Shelf decks & status-colored front beams
    for (const y of [0.25, 2.2, 4.15, 6.1]) {
      box([0, y, 0], [4.4, 0.12, 3.2], '#4b5457');
      box([0, y, 1.56], [4.5, 0.2, 0.14], frameColor);
    }

    // Glowing health status beacon atop rack front-right upright
    if (!dimOut) {
      box([2.1, 6.45, 1.5], [0.34, 0.34, 0.34], palette.beacon, {
        emissive: effectiveColor === 'grey' ? undefined : palette.beacon,
      });
    }

    // Cartons on shelves
    for (const item of rack.items) {
      if (item.quantity_on_hand <= 0) continue;
      const itemPalette = RACK_HEX[item.rack_color];
      const base = at(origin, [0, 0.38 + (item.level - 1) * 1.95, 0]);
      const carton = (pos: Vec3, size: Vec3, color: string) =>
        add(key, at(base, pos), size, dimOut ? '#3b444b' : color, { rackKey: key });

      carton([0, 0.08, 0], [3.8, 0.16, 2.7], '#7a6345');
      const count = Math.min(4, Math.max(1, Math.ceil(item.quantity_on_hand / 110)));
      for (let i = 0; i < count; i++) {
        const x = -0.96 + (i % 2) * 1.9;
        const z = 0.66 - Math.floor(i / 2) * 1.32;
        carton([x, 0.78, z], [1.72, 1.25, 1.12], itemPalette.carton);
        carton([x, 0.78, z + 0.57], [0.46, 0.28, 0.02], '#e2dfd7');
      }
    }
  }

  // On-site trucks at active loading docks
  for (const truck of layout.trucks) {
    const key = `truck:${layout.site.id}:${truck.truckCode}`;
    const box = (local: Vec3, size: Vec3, color: string, emissive?: string) =>
      add(key, at(truck.position, local), size, color, { emissive });
    box([0, 1.7, -1.8], [3.1, 2.7, 9.6], '#cfd4ce');
    box([0, 0.65, 0], [2.7, 0.35, 12], '#242e35');
    box([0, 1.45, 4.5], [3.15, 2.3, 2.6], '#df9f3c');
    box([0, 2.0, 5.82], [2.65, 0.85, 0.05], '#213a45');
    box([0, 0.8, 5.85], [3.2, 0.25, 0.15], '#5e6b73');
    for (const x of [-1.55, 1.55]) {
      for (const z of [-4.6, -3.3, 4.5]) wheel(key, at(truck.position, [x, 0.55, z]), 0.55);
    }
    for (const x of [-1.12, 1.12]) {
      box([x, 1.1, 5.85], [0.45, 0.2, 0.1], '#ffe2a0', '#ffd077');
    }
  }

  // Site border perimeter strips
  for (const side of [-1, 1]) {
    add(siteKey, [0, 0.04, side * (MAP_HALF_SIZE - 0.5)], [MAP_HALF_SIZE * 2 - 1, 0.08, 0.15], '#a87f3c', flat);
    add(siteKey, [side * (MAP_HALF_SIZE - 0.5), 0.04, 0], [0.15, 0.08, MAP_HALF_SIZE * 2 - 1], '#a87f3c', flat);
  }

  return {
    parts,
    labels: layout.site.docks.map(d => ({
      key: `dock:${layout.site.id}:${d.dock_number}`,
      number: d.dock_number,
      position: [dockX(d.dock_number), 4.85, DOCK_Z + 0.6],
    })),
  };
}

export function groupParts(parts: ScenePart[]) {
  const groups = new Map<string, ScenePart[]>();
  for (const part of parts) {
    const key = `${part.kind}:${part.emissive ?? 'lit'}:${part.castShadow}`;
    const group = groups.get(key) ?? [];
    group.push(part);
    groups.set(key, group);
  }
  return [...groups.values()];
}

export function selectedParts(parts: ScenePart[], selectedKey: string | null, siteKey: string) {
  return selectedKey
    ? parts.filter(p => selectedKey === siteKey || p.key === selectedKey || p.rackKey === selectedKey)
    : [];
}

export function partMatrices(parts: ScenePart[]) {
  const buffer = new Float32Array(parts.length * 16);
  const matrix = new Matrix4();
  const position = new Vector3();
  const scale = new Vector3();
  const wheelRotation = new Quaternion().setFromEuler(new Euler(0, 0, Math.PI / 2));
  const identity = new Quaternion();
  parts.forEach((part, i) => {
    matrix.compose(
      position.fromArray(part.position),
      part.kind === 'wheel' ? wheelRotation : identity,
      scale.fromArray(part.size),
    );
    matrix.toArray(buffer, i * 16);
  });
  return buffer;
}
