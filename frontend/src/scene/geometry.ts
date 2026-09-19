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

