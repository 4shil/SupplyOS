import type { SceneSite } from '../api/types';

export const MAP_HALF_SIZE = 72;
export const ELEVATION = Math.atan(1 / Math.sqrt(2));
export const DOCK_Z = 10;

export const dockX = (dockNumber: number) => (dockNumber - 3.5) * 7;

export const rackPosition = (aisle: string, rack: number): [number, number, number] => [
  -21 + (aisle.toUpperCase().charCodeAt(0) - 65) * 14,
  0,
  -26 + (rack - 1) * 7,
];

export interface PlacedTruck {
  truckCode: string;
  dockNumber: number;
  status: string;
  orderNumber: string;
  direction: string;
  cargoQty: number;
  weightKg: number;
  position: [number, number, number];
}

export interface SiteLayout {
  site: SceneSite;
  trucks: PlacedTruck[];
}

export function buildSiteLayout(site: SceneSite): SiteLayout {
  const onSiteTrucks = site.trucks.filter(t => t.on_site);
  const trucks: PlacedTruck[] = onSiteTrucks.map((t, idx) => ({
    truckCode: t.truck_code,
    dockNumber: t.dock_number,
    status: t.status,
    orderNumber: t.order_number,
    direction: t.direction,
    cargoQty: t.cargo_qty,
    weightKg: t.weight_kg,
    position: [dockX(t.dock_number || (idx % 6) + 1), 0, 17],
  }));
  return { site, trucks };
}

export function cameraLimits(width: number, height: number, zoom: number) {
  const safeW = Math.max(320, width);
  const safeH = Math.max(240, height);
  const minimumZoom = (safeW + safeH / Math.sin(ELEVATION)) / (2 * Math.SQRT2 * (MAP_HALF_SIZE - 1));
  const effectiveZoom = Math.max(zoom, minimumZoom);
  const extent = (safeW + safeH / Math.sin(ELEVATION)) / (2 * Math.SQRT2 * effectiveZoom);
  return { minimumZoom, maxTarget: Math.max(0, MAP_HALF_SIZE - extent - 0.5) };
}
