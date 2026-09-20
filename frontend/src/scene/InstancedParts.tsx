import { createContext, memo, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { useThree, type ThreeEvent } from '@react-three/fiber';
import {
  BoxGeometry,
  CanvasTexture,
  Color,
  CylinderGeometry,
  EdgesGeometry,
  InstancedBufferAttribute,
  InstancedMesh,
  Matrix4,
  MeshStandardMaterial,
  PlaneGeometry,
  ShaderMaterial,
  SRGBColorSpace,
  type BufferGeometry,
  type Material,
} from 'three';
import { groupParts, partMatrices, type GeometryLayout, type ScenePart } from './geometry';

const GLOW_COLORS = ['#ffb43c', '#3c9f71', '#ffd077', '#22c55e', '#f59e0b', '#ef4444', '#3b82f6'];

