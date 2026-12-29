import { Euler, Matrix4, Quaternion, Vector3 } from 'three';
import type { RackColor, SceneRack, WarehouseViewMode } from '../api/types';
import { DOCK_Z, MAP_HALF_SIZE, dockX, rackPosition, type SiteLayout } from './layout';

export type Vec3 = [number, number, number];

export type SurfaceKind = 'default' | 'concrete' | 'metal' | 'cardboard' | 'wood' | 'asphalt';

export interface ScenePart {
  key: string;
  rackKey?: string;
  position: Vec3;
  size: Vec3;
  kind: 'box' | 'wheel';
  surface?: SurfaceKind;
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

  // Apron, slab, back & side walls (procedural PBR textured architectural surfaces)
  add(siteKey, [0, -0.25, 0], [MAP_HALF_SIZE * 2, 0.5, MAP_HALF_SIZE * 2], '#e2e8de', { ...flat, surface: 'concrete' });
  add(siteKey, [0, 0.04, -12], [54, 0.08, 44], '#f3f6f0', { ...flat, surface: 'concrete' });
  add(siteKey, [0, 3.2, -34], [55, 6.4, 0.55], '#c2ceba', { surface: 'metal' });
  add(siteKey, [-27.5, 1.15, -12], [0.55, 2.3, 44], '#cfd9c8', { surface: 'concrete' });
  add(siteKey, [27.5, 1.15, -12], [0.55, 2.3, 44], '#cfd9c8', { surface: 'concrete' });
  add(siteKey, [0, 0.12, DOCK_Z], [55, 0.24, 0.55], '#8a9881', { ...flat, surface: 'metal' });

  // Architectural wall pilasters & subtle parapet trim
  for (const cx of [-27.1, -18, -9, 0, 9, 18, 27.1]) {
    add(siteKey, [cx, 3.2, -33.55], [0.55, 6.4, 0.45], '#8a9881', { surface: 'metal' });
  }
  for (const cz of [-28, -18, -8, 2]) {
    add(siteKey, [-27.15, 1.15, cz], [0.35, 2.3, 0.55], '#96a58e', { surface: 'metal' });
    add(siteKey, [27.15, 1.15, cz], [0.35, 2.3, 0.55], '#96a58e', { surface: 'metal' });
  }
  add(siteKey, [0, 6.48, -34], [55.3, 0.18, 0.72], '#163300', { surface: 'metal' });

  // Dock overhang canopy spanning the loading bays
  add(siteKey, [0, 5.55, DOCK_Z + 1.35], [46, 0.22, 2.7], '#1e350d', { surface: 'metal' });
  add(siteKey, [0, 5.7, DOCK_Z + 1.35], [46.2, 0.08, 2.8], '#9fe870', { ...flat, surface: 'metal' });
  for (const bx of [-21, -7, 7, 21]) {
    add(siteKey, [bx, 5.05, DOCK_Z + 0.9], [0.18, 0.9, 1.5], '#3a4a33', { surface: 'metal' });
  }

  // Painted floor cross-aisle safety lane behind the docks (z = +3.2)
  add(siteKey, [0, 0.088, 3.2], [50, 0.015, 3.0], '#e6ede2', { ...flat, surface: 'concrete' });
  for (const lz of [1.7, 4.7]) {
    add(siteKey, [0, 0.092, lz], [50, 0.015, 0.14], '#92a885', flat);
  }
  for (let dx = -22; dx <= 22; dx += 4.4) {
    add(siteKey, [dx, 0.093, 3.2], [1.8, 0.015, 0.12], '#f6f8f4', flat);
  }

  // Exterior textured asphalt loading yard apron
  add(siteKey, [0, 0.018, 20.5], [48, 0.02, 20], '#cdd4c9', { ...flat, surface: 'asphalt' });

  // Helper: draw a lightweight painted floor zone outline
  const zoneBox = (cx: number, cz: number, w: number, d: number, fill: string, border: string) => {
    add(siteKey, [cx, 0.086, cz], [w, 0.012, d], fill, { ...flat, surface: 'concrete' });
    add(siteKey, [cx, 0.092, cz - d / 2], [w, 0.015, 0.14], border, flat);
    add(siteKey, [cx, 0.092, cz + d / 2], [w, 0.015, 0.14], border, flat);
    add(siteKey, [cx - w / 2, 0.092, cz], [0.14, 0.015, d], border, flat);
    add(siteKey, [cx + w / 2, 0.092, cz], [0.14, 0.015, d], border, flat);
  };

  // Helper: lightweight textured electric forklift
  const addForklift = (fx: number, fz: number, dirZ: 1 | -1 = 1) => {
    add(siteKey, [fx, 0.55, fz], [1.55, 0.72, 2.2], '#9fe870', { surface: 'metal' });
    add(siteKey, [fx, 0.95, fz - dirZ * 0.55], [1.45, 0.52, 0.9], '#163300', { surface: 'metal' });
    for (const px of [-0.62, 0.62]) {
      add(siteKey, [fx + px, 1.55, fz - dirZ * 0.78], [0.1, 1.25, 0.1], '#163300', { surface: 'metal' });
      add(siteKey, [fx + px, 1.55, fz + dirZ * 0.25], [0.1, 1.25, 0.1], '#163300', { surface: 'metal' });
    }
    add(siteKey, [fx, 2.2, fz - dirZ * 0.26], [1.38, 0.1, 1.18], '#163300', { surface: 'metal' });
    add(siteKey, [fx, 2.38, fz - dirZ * 0.26], [0.22, 0.22, 0.22], '#f59e0b', { emissive: '#f59e0b' });
    for (const px of [-0.42, 0.42]) {
      add(siteKey, [fx + px, 1.45, fz + dirZ * 1.15], [0.12, 2.4, 0.14], '#2c3d24', { surface: 'metal' });
      add(siteKey, [fx + px, 0.22, fz + dirZ * 1.9], [0.14, 0.08, 1.45], '#4b5e42', { surface: 'metal' });
    }
    for (const px of [-0.78, 0.78]) {
      wheel(siteKey, [fx + px, 0.34, fz - 0.65], 0.34);
      wheel(siteKey, [fx + px, 0.38, fz + 0.62], 0.38);
    }
  };

  // Dynamic open-floor operational zones (auto-hidden if a warehouse places racks at x > 2)
  const hasRightRacks = layout.site.racks.some(r => rackPosition(r.aisle, r.rack)[0] > 2);
  if (!hasRightRacks) {
    // 1. Operations Control Office (dispatch & inventory desk)
    zoneBox(18.5, -28, 12.5, 8.5, '#e8efe4', '#163300');
    add(siteKey, [18.5, 1.85, -32.1], [12.2, 3.7, 0.22], '#f2f5f0', { surface: 'concrete' });
    add(siteKey, [24.5, 1.85, -28], [0.22, 3.7, 8.2], '#f2f5f0', { surface: 'concrete' });
    add(siteKey, [12.4, 1.85, -28], [0.22, 3.7, 8.2], '#dce8d7', { surface: 'metal' });
    add(siteKey, [18.5, 1.85, -23.9], [12.2, 3.7, 0.22], '#c9e2bd', { surface: 'metal' });
    add(siteKey, [18.5, 3.78, -28], [12.6, 0.18, 8.6], '#163300', { surface: 'metal' });
    add(siteKey, [18.5, 3.92, -28], [12.7, 0.08, 8.7], '#9fe870', { ...flat, surface: 'metal' });
    add(siteKey, [18.5, 0.85, -29.8], [4.2, 0.12, 1.4], '#8f724f', { surface: 'wood' });
    add(siteKey, [18.5, 1.25, -30.1], [1.2, 0.68, 0.1], '#163300', { surface: 'metal' });

    // 2. Packing & QC Station (order verification benches + outbound roller conveyor)
    zoneBox(15.5, -13, 17, 13, '#eff4ec', '#8aa57c');
    for (const wz of [-16.2, -10.2]) {
      add(siteKey, [12.5, 0.95, wz], [5.8, 0.14, 2.0], '#9e825a', { surface: 'wood' });
      for (const lx of [-2.6, 2.6]) {
        for (const lz of [-0.8, 0.8]) {
          add(siteKey, [12.5 + lx, 0.45, wz + lz], [0.16, 0.9, 0.16], '#2f3f26', { surface: 'metal' });
        }
      }
      add(siteKey, [10.6, 1.38, wz - 0.55], [0.9, 0.62, 0.08], '#163300', { surface: 'metal' });
      add(siteKey, [13.2, 1.35, wz], [1.1, 0.68, 0.9], '#c7a26f', { surface: 'cardboard' });
      add(siteKey, [14.5, 1.25, wz + 0.1], [0.85, 0.5, 0.8], '#b59260', { surface: 'cardboard' });
    }
    add(siteKey, [20.5, 0.62, -13.2], [1.8, 0.18, 9.6], '#4b5e42', { surface: 'metal' });
    for (let rz = -17.4; rz <= -9.0; rz += 1.4) {
      add(siteKey, [20.5, 0.74, rz], [1.55, 0.08, 0.16], '#9fe870', { ...flat, surface: 'metal' });
    }
    add(siteKey, [20.5, 1.05, -15.2], [1.1, 0.62, 1.0], '#c7a26f', { surface: 'cardboard' });
    add(siteKey, [20.5, 1.05, -11.4], [1.1, 0.62, 1.0], '#9ab389', { surface: 'cardboard' });

    // 3. Outbound Staging & Forklift Charging Bay
    zoneBox(17.5, -1.8, 12.5, 6.2, '#edf3e9', '#9fe870');
    add(siteKey, [14.2, 0.16, -2.2], [2.4, 0.16, 2.2], '#8c6f4a', { surface: 'wood' });
    add(siteKey, [14.2, 0.82, -2.2], [2.0, 1.15, 1.8], '#c49d68', { surface: 'cardboard' });
    add(siteKey, [17.4, 0.16, -2.2], [2.4, 0.16, 2.2], '#8c6f4a', { surface: 'wood' });
    add(siteKey, [17.4, 0.7, -2.2], [2.0, 0.9, 1.8], '#7eb362', { surface: 'cardboard' });
    add(siteKey, [22.8, 0.95, -4.4], [0.7, 1.9, 0.55], '#163300', { surface: 'metal' });
    add(siteKey, [22.8, 1.55, -4.1], [0.35, 0.25, 0.06], '#9fe870', { emissive: '#9fe870' });
    addForklift(21.2, -1.6, 1);
  }

  // Active electric forklift dynamically aligned in the cross-aisle toward the most urgent rack
  const urgentRack = layout.site.racks.find(r => {
    const c = resolveRackColorForMode(r, viewMode);
    return c === 'red' || c === 'yellow';
  });
  const activeForkliftX = urgentRack ? rackPosition(urgentRack.aisle, urgentRack.rack)[0] + 4.5 : -2.5;
  addForklift(Math.max(-20, Math.min(20, activeForkliftX)), 3.2, -1);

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

    // Dynamic staging pallets directly behind occupied docks (live from active orders/trucks)
    if (active) {
      const dockTruck = layout.trucks.find(t => t.dockNumber === dock.dock_number);
      const wrapColor = dockTruck?.direction === 'outbound' ? '#5c93c9' : '#76b553';
      for (const px of [-1.25, 1.25]) {
        add(key, [origin[0] + px, 0.16, 6.7], [2.0, 0.16, 1.8], '#8c6f4a', { surface: 'wood' });
        add(key, [origin[0] + px, 0.72, 6.7], [1.75, 0.96, 1.55], wrapColor, { surface: 'cardboard' });
        add(key, [origin[0] + px, 1.23, 6.7], [1.75, 0.06, 0.2], '#e8efe5', flat);
      }
    }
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
        box([x, 3.1, z], [0.16, 6.2, 0.16], '#2d3b43', { surface: 'metal' });
      }
    }
    // Shelf decks & status-colored front beams
    for (const y of [0.25, 2.2, 4.15, 6.1]) {
      box([0, y, 0], [4.4, 0.12, 3.2], '#4b5457', { surface: 'metal' });
      box([0, y, 1.56], [4.5, 0.2, 0.14], frameColor, { surface: 'metal' });
    }

    // Glowing health status beacon atop rack front-right upright
    if (!dimOut) {
      box([2.1, 6.45, 1.5], [0.34, 0.34, 0.34], palette.beacon, {
        emissive: effectiveColor === 'grey' ? undefined : palette.beacon,
      });
    }

    // Dynamic floor alert halo ring for critical (red) racks so urgent SKUs stand out instantly
    if (!dimOut && effectiveColor === 'red') {
      box([0, 0.095, -2.05], [5.4, 0.02, 0.26], '#ef4444', { emissive: '#ef4444', castShadow: false });
      box([0, 0.095, 2.05], [5.4, 0.02, 0.26], '#ef4444', { emissive: '#ef4444', castShadow: false });
      box([-2.6, 0.095, 0], [0.26, 0.02, 4.35], '#ef4444', { emissive: '#ef4444', castShadow: false });
      box([2.6, 0.095, 0], [0.26, 0.02, 4.35], '#ef4444', { emissive: '#ef4444', castShadow: false });
    }

    // Safety yellow rack end-cap corner protectors
    for (const sx of [-2.22, 2.22]) {
      box([sx, 0.45, 1.62], [0.16, 0.9, 0.16], '#f5b700');
    }

    // Cartons on shelves
    for (const item of rack.items) {
      if (item.quantity_on_hand <= 0) continue;
      const itemPalette = RACK_HEX[item.rack_color];
      const base = at(origin, [0, 0.38 + (item.level - 1) * 1.95, 0]);
      const carton = (pos: Vec3, size: Vec3, color: string, surface: SurfaceKind = 'cardboard') =>
        add(key, at(base, pos), size, dimOut ? '#3b444b' : color, { rackKey: key, surface });

      carton([0, 0.08, 0], [3.8, 0.16, 2.7], '#7a6345', 'wood');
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
    const box = (local: Vec3, size: Vec3, color: string, emissive?: string, surface: SurfaceKind = 'metal') =>
      add(key, at(truck.position, local), size, color, { emissive, surface });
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
    const key = `${part.kind}:${part.surface ?? 'default'}:${part.emissive ?? 'lit'}:${part.castShadow}`;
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
