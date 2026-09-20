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

const WarehouseMesh = memo(function WarehouseMesh({
  site,
  selectedKey,
  colorFilter,
  viewMode,
  onSelect,
}: {
  site: SceneSite;
  selectedKey: string | null;
  colorFilter: RackColor | 'all';
  viewMode: WarehouseViewMode;
  onSelect: (key: string) => void;
}) {
  const siteKey = `site:${site.id}`;
  const layout = useMemo(() => buildSiteLayout(site), [site]);
  const geometry = useMemo(
    () => buildWarehouseGeometry(layout, siteKey, colorFilter, viewMode),
    [layout, siteKey, colorFilter, viewMode],
  );
  const selected = useMemo(
    () => selectedParts(geometry.parts, selectedKey, siteKey),
    [geometry.parts, selectedKey, siteKey],
  );

  return (
    <>
      <InstancedWarehouseParts geometry={geometry} selected={selected} onSelect={onSelect} />
      <Grid
        position={[0, 0.015, 0]}
        args={[144, 144]}
        cellSize={2}
        cellThickness={0.5}
        cellColor="#3e4b52"
        sectionSize={10}
        sectionThickness={0.8}
        sectionColor="#57666e"
        fadeDistance={180}
        fadeStrength={1}
        infiniteGrid={false}
      />
    </>
  );
});

function Apron({
  sitesCount,
  onSelectSite,
}: {
  sitesCount: number;
  onSelectSite: () => void;
}) {
  const { gl, invalidate } = useThree();
  useLayoutEffect(() => {
    gl.shadowMap.autoUpdate = false;
    gl.shadowMap.needsUpdate = true;
    invalidate();
  }, [gl, invalidate]);

  return (
    <mesh
      position={[Math.max(0, sitesCount - 1) * 90, -0.55, 0]}
      receiveShadow
      onClick={e => {
        e.stopPropagation();
        if (e.delta <= 5) onSelectSite();
      }}
    >
      <boxGeometry args={[Math.max(1, sitesCount - 1) * 180 + MAP_HALF_SIZE * 2, 0.5, 144]} />
      <meshStandardMaterial color="#243036" roughness={0.8} metalness={0.1} />
    </mesh>
  );
}

