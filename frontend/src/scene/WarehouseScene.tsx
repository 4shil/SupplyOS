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
        intensity={2.2}
        color="#fffaf0"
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
        cellColor="#cbd4c5"
        sectionSize={10}
        sectionThickness={0.85}
        sectionColor="#a8b6a0"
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
      <meshStandardMaterial color="#dce3d8" roughness={0.9} metalness={0.04} />
    </mesh>
  );
}

export const WarehouseScene = memo(function WarehouseScene({
  sites,
  activeSiteId,
  selectedKey,
  colorFilter,
  viewMode = 'current_inventory',
  onSelectKey,
}: {
  sites: SceneSite[];
  activeSiteId: number | null;
  selectedKey: string | null;
  colorFilter: RackColor | 'all';
  viewMode?: WarehouseViewMode;
  onSelectKey: (key: string) => void;
}) {
  const activeIdx = Math.max(
    0,
    sites.findIndex(s => s.id === activeSiteId),
  );
  let cameraTarget: [number, number, number] = [activeIdx * 180, 0, 0];
  if (selectedKey && selectedKey.startsWith('rack:')) {
    const parts = selectedKey.slice(5).split('/');
    const sid = Number(parts[0]);
    const aisle = parts[1];
    const rackNum = Number(parts[2]);
    const activeSite = sites[activeIdx];
    if (activeSite && activeSite.id === sid && aisle && !Number.isNaN(rackNum)) {
      const [rx, , rz] = rackPosition(aisle, rackNum);
      cameraTarget = [activeIdx * 180 + rx * 0.75, 0, rz * 0.75];
    }
  }

  return (
    <Canvas
      orthographic
      frameloop="demand"
      shadows={{ type: PCFSoftShadowMap }}
      dpr={[1, 1.5]}
      camera={{ position: [52, 52, 52], zoom: 12, near: 0.1, far: 350 }}
      gl={{ antialias: true, powerPreference: 'default' }}
      fallback={<div className="empty-state">WebGL is required to render the 3D warehouse scene.</div>}
    >
      <color attach="background" args={['#ebf0e8']} />
      <hemisphereLight args={['#ffffff', '#c4cebe', 2.2]} />
      <CampusLight />
      <Apron
        sitesCount={sites.length}
        onSelectSite={() => {
          const site = sites[activeIdx];
          if (site) onSelectKey(`site:${site.id}`);
        }}
      />
      <GeometryResources>
        {sites.map((site, idx) => (
          <group key={site.id} position={[idx * 180, 0, 0]}>
            <WarehouseMesh
              site={site}
              selectedKey={selectedKey}
              colorFilter={colorFilter}
              viewMode={viewMode}
              onSelect={onSelectKey}
            />
          </group>
        ))}
      </GeometryResources>
      <StrategyCamera focus={cameraTarget} />
    </Canvas>
  );
});
