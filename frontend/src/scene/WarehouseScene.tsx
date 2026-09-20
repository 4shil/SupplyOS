import { memo, useLayoutEffect, useMemo, useRef } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { Grid } from '@react-three/drei';
import { DirectionalLight, Object3D, PCFSoftShadowMap } from 'three';
import type { MapControls } from 'three-stdlib';
import type { RackColor, SceneSite, WarehouseViewMode } from '../api/types';
import { buildWarehouseGeometry, selectedParts } from './geometry';
import { GeometryResources, InstancedWarehouseParts } from './InstancedParts';
import { buildSiteLayout, MAP_HALF_SIZE, rackPosition } from './layout';
import { StrategyCamera } from './StrategyCamera';

export interface WarehouseSiteNode {
  site: SceneSite;
  position: [number, number, number];
}

function CampusLight() {
  const light = useRef<DirectionalLight>(null);
  const target = useMemo(() => new Object3D(), []);
  const controls = useThree(s => s.controls) as MapControls | null;
  const gl = useThree(s => s.gl);

  useFrame(() => {
    if (!light.current || !controls || target.position.equals(controls.target)) return;
    target.position.copy(controls.target);
    light.current.position.set(target.position.x - 25, 55, target.position.z + 20);
    target.updateMatrixWorld();
    gl.shadowMap.needsUpdate = true;
  });

  return (
    <>
      <primitive object={target} />
      <directionalLight
        ref={light}
        target={target}
        position={[-25, 55, 20]}
        intensity={2.9}
        color="#ffe8c2"
        castShadow
        shadow-mapSize={[1536, 1536]}
        shadow-camera-left={-65}
        shadow-camera-right={65}
        shadow-camera-top={65}
        shadow-camera-bottom={-65}
        shadow-camera-near={1}
        shadow-camera-far={150}
        shadow-bias={-0.0003}
        shadow-normalBias={0.04}
        shadow-radius={2}
      />
    </>
  );
}

