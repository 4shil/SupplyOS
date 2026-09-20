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

function makeResources() {
  const box = new BoxGeometry(1, 1, 1);
  const wheel = new CylinderGeometry(0.5, 0.5, 1, 10);
  const label = new PlaneGeometry(1.1, 0.55);
  const lit = new MeshStandardMaterial({ color: '#ffffff', roughness: 0.76, metalness: 0.14 });
  const wheelMaterial = new MeshStandardMaterial({ color: '#ffffff', roughness: 0.9 });
  const glow = new Map(
    GLOW_COLORS.map(color => [
      color,
      new MeshStandardMaterial({
        color: '#ffffff',
        roughness: 0.5,
        metalness: 0.1,
        emissive: color,
        emissiveIntensity: 0.85,
      }),
    ]),
  );

  const canvas = document.createElement('canvas');
  canvas.width = 768;
  canvas.height = 64;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = '#152128';
  ctx.fillRect(0, 0, 768, 64);
  ctx.fillStyle = '#e2e6df';
  ctx.font = '600 44px system-ui';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  for (let i = 0; i < 6; i++) {
    ctx.fillText(String(i + 1).padStart(2, '0'), i * 128 + 64, 34);
  }
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;

