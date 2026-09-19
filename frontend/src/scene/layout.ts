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

