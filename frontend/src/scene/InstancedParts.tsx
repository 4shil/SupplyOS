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
  RepeatWrapping,
  ShaderMaterial,
  SRGBColorSpace,
  type BufferGeometry,
  type Material,
} from 'three';
import { groupParts, partMatrices, type GeometryLayout, type ScenePart, type SurfaceKind } from './geometry';

const GLOW_COLORS = ['#ffb43c', '#3c9f71', '#ffd077', '#22c55e', '#f59e0b', '#ef4444', '#3b82f6'];

// Lightweight deterministic procedural textures (zero network requests, tiny memory footprint)
function seededRand(seed: number) {
  let s = seed % 2147483647;
  if (s <= 0) s += 2147483646;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
}

function makeProceduralTexture(
  draw: (ctx: CanvasRenderingContext2D, size: number) => void,
  size = 256,
  repeat = 1,
) {
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  draw(c.getContext('2d')!, size);
  const tex = new CanvasTexture(c);
  tex.wrapS = RepeatWrapping;
  tex.wrapT = RepeatWrapping;
  tex.repeat.set(repeat, repeat);
  tex.needsUpdate = true;
  return tex;
}

function buildSurfaceMaterials() {
  const textures: CanvasTexture[] = [];
  const register = (t: CanvasTexture, isColor = true) => {
    if (isColor) t.colorSpace = SRGBColorSpace;
    textures.push(t);
    return t;
  };

  // 1. Brushed architectural concrete (floor slab & walls)
  const concreteMap = register(
    makeProceduralTexture((ctx, s) => {
      const rand = seededRand(101);
      ctx.fillStyle = '#f5f6f4';
      ctx.fillRect(0, 0, s, s);
      for (let i = 0; i < 4200; i++) {
        const v = 228 + Math.floor(rand() * 24);
        ctx.fillStyle = `rgba(${v},${v},${v - 2},0.32)`;
        ctx.fillRect(rand() * s, rand() * s, 2 + rand() * 3, 2 + rand() * 3);
      }
      // Subtle concrete expansion joint lines
      ctx.strokeStyle = 'rgba(150,162,145,0.22)';
      ctx.lineWidth = 2;
      ctx.strokeRect(1, 1, s - 2, s - 2);
      ctx.beginPath();
      ctx.moveTo(s / 2, 0);
      ctx.lineTo(s / 2, s);
      ctx.moveTo(0, s / 2);
      ctx.lineTo(s, s / 2);
      ctx.stroke();
    }, 256, 4),
  );

  // 2. Ribbed / brushed architectural metal (racks, canopy, trailers, pilasters)
  const metalMap = register(
    makeProceduralTexture((ctx, s) => {
      const rand = seededRand(202);
      ctx.fillStyle = '#eef0ee';
      ctx.fillRect(0, 0, s, s);
      for (let x = 0; x < s; x += 16) {
        const grad = ctx.createLinearGradient(x, 0, x + 16, 0);
        grad.addColorStop(0, 'rgba(255,255,255,0.26)');
        grad.addColorStop(0.5, 'rgba(120,130,122,0.16)');
        grad.addColorStop(1, 'rgba(255,255,255,0.12)');
        ctx.fillStyle = grad;
        ctx.fillRect(x, 0, 16, s);
      }
      for (let i = 0; i < 900; i++) {
        const a = 0.04 + rand() * 0.06;
        ctx.fillStyle = `rgba(255,255,255,${a})`;
        ctx.fillRect(rand() * s, rand() * s, 1, 12 + rand() * 20);
      }
    }, 256, 1),
  );

  // 3. Corrugated kraft cardboard (cartons & wrapped pallets)
  const cardboardMap = register(
    makeProceduralTexture((ctx, s) => {
      const rand = seededRand(303);
      ctx.fillStyle = '#f2eee7';
      ctx.fillRect(0, 0, s, s);
      // Horizontal paper fibers
      for (let y = 0; y < s; y += 3) {
        const shade = 215 + Math.floor(rand() * 32);
        ctx.fillStyle = `rgba(${shade},${shade - 6},${shade - 16},0.28)`;
        ctx.fillRect(0, y, s, 2);
      }
      // Subtle box tape seam across center
      ctx.fillStyle = 'rgba(255,250,238,0.48)';
      ctx.fillRect(0, s * 0.44, s, s * 0.12);
      ctx.strokeStyle = 'rgba(120,102,78,0.22)';
      ctx.lineWidth = 2;
      ctx.strokeRect(1, 1, s - 2, s - 2);
    }, 128, 1),
  );

  // 4. Wood pallet planks
  const woodMap = register(
    makeProceduralTexture((ctx, s) => {
      const rand = seededRand(404);
      ctx.fillStyle = '#ede6d9';
      ctx.fillRect(0, 0, s, s);
      const planks = 5;
      const ph = s / planks;
      for (let p = 0; p < planks; p++) {
        const y0 = p * ph;
        for (let i = 0; i < 180; i++) {
          const v = 185 + Math.floor(rand() * 55);
          ctx.fillStyle = `rgba(${v},${v - 14},${v - 34},0.22)`;
          ctx.fillRect(0, y0 + rand() * ph, s, 1 + rand() * 2);
        }
        ctx.fillStyle = 'rgba(65,48,30,0.28)';
        ctx.fillRect(0, y0, s, 3);
      }
    }, 128, 1),
  );

  // 5. Fine aggregate asphalt (exterior loading yard)
  const asphaltMap = register(
    makeProceduralTexture((ctx, s) => {
      const rand = seededRand(505);
      ctx.fillStyle = '#e7eae5';
      ctx.fillRect(0, 0, s, s);
      for (let i = 0; i < 9000; i++) {
        const v = 175 + Math.floor(rand() * 75);
        ctx.fillStyle = `rgba(${v},${v},${v - 2},0.4)`;
        ctx.fillRect(rand() * s, rand() * s, 2, 2);
      }
    }, 256, 3),
  );

  const surfaces: Record<SurfaceKind, MeshStandardMaterial> = {
    default: new MeshStandardMaterial({ color: '#ffffff', roughness: 0.74, metalness: 0.12 }),
    concrete: new MeshStandardMaterial({
      color: '#ffffff',
      map: concreteMap,
      bumpMap: concreteMap,
      bumpScale: 0.04,
      roughness: 0.88,
      metalness: 0.04,
    }),
    metal: new MeshStandardMaterial({
      color: '#ffffff',
      map: metalMap,
      bumpMap: metalMap,
      bumpScale: 0.03,
      roughness: 0.42,
      metalness: 0.38,
    }),
    cardboard: new MeshStandardMaterial({
      color: '#ffffff',
      map: cardboardMap,
      bumpMap: cardboardMap,
      bumpScale: 0.035,
      roughness: 0.9,
      metalness: 0.02,
    }),
    wood: new MeshStandardMaterial({
      color: '#ffffff',
      map: woodMap,
      bumpMap: woodMap,
      bumpScale: 0.05,
      roughness: 0.92,
      metalness: 0.0,
    }),
    asphalt: new MeshStandardMaterial({
      color: '#ffffff',
      map: asphaltMap,
      bumpMap: asphaltMap,
      bumpScale: 0.06,
      roughness: 0.95,
      metalness: 0.02,
    }),
  };

  return { surfaces, textures };
}

function makeResources() {
  const box = new BoxGeometry(1, 1, 1);
  const wheel = new CylinderGeometry(0.5, 0.5, 1, 10);
  const label = new PlaneGeometry(1.1, 0.55);
  const { surfaces, textures } = buildSurfaceMaterials();
  const lit = surfaces.default;
  const wheelMaterial = new MeshStandardMaterial({ color: '#ffffff', roughness: 0.92, metalness: 0.05 });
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

  const labelMaterial = new ShaderMaterial({
    uniforms: { atlas: { value: texture } },
    vertexShader: `attribute float labelIndex; varying vec2 labelUv;
      void main() { labelUv = vec2((uv.x + labelIndex) / 6.0, uv.y);
        gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0); }`,
    fragmentShader: `uniform sampler2D atlas; varying vec2 labelUv;
      void main() { gl_FragColor = texture2D(atlas, labelUv);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });

  const boxEdges = new EdgesGeometry(box);
  const wheelEdges = new EdgesGeometry(wheel);
  const outline = new ShaderMaterial({
    uniforms: { color: { value: new Color('#ffb43c') } },
    vertexShader: `attribute mat4 instanceTransform;
      void main() { gl_Position = projectionMatrix * modelViewMatrix * instanceTransform * vec4(position, 1.0); }`,
    fragmentShader: `uniform vec3 color; void main() { gl_FragColor = vec4(color, 1.0);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`,
    depthWrite: false,
  });

  return { box, wheel, label, lit, surfaces, textures, wheelMaterial, glow, texture, labelMaterial, boxEdges, wheelEdges, outline };
}

const Resources = createContext<ReturnType<typeof makeResources> | null>(null);

export function GeometryResources({ children }: { children: ReactNode }) {
  const [resources] = useState(makeResources);
  useEffect(() => () => {
    resources.box.dispose();
    resources.wheel.dispose();
    resources.label.dispose();
    resources.wheelMaterial.dispose();
    resources.boxEdges.dispose();
    resources.wheelEdges.dispose();
    Object.values(resources.surfaces).forEach(m => m.dispose());
    resources.textures.forEach(t => t.dispose());
    resources.glow.forEach(m => m.dispose());
    resources.texture.dispose();
    resources.labelMaterial.dispose();
    resources.outline.dispose();
  }, [resources]);
  return <Resources.Provider value={resources}>{children}</Resources.Provider>;
}

function useResources() {
  const res = useContext(Resources);
  if (!res) throw new Error('GeometryResources must wrap InstancedWarehouseParts');
  return res;
}

function clickPart(event: ThreeEvent<MouseEvent>, key: string | undefined, onSelect: (key: string) => void) {
  event.stopPropagation();
  if (key && event.delta <= 5) onSelect(key);
}

const PartBatch = memo(function PartBatch({ parts, onSelect }: { parts: ScenePart[]; onSelect: (key: string) => void }) {
  const resources = useResources();
  const mesh = useRef<InstancedMesh>(null);
  const { gl, invalidate } = useThree();
  const first = parts[0];
  const geometry = first.kind === 'box' ? resources.box : resources.wheel;
  const material = first.emissive
    ? (resources.glow.get(first.emissive) ?? resources.lit)
    : first.kind === 'wheel'
      ? resources.wheelMaterial
      : resources.surfaces[first.surface ?? 'default'];

  useLayoutEffect(() => {
    const object = mesh.current!;
    const matrices = partMatrices(parts);
    const matrix = new Matrix4();
    const color = new Color();
    parts.forEach((part, index) => {
      object.setMatrixAt(index, matrix.fromArray(matrices, index * 16));
      object.setColorAt(index, color.set(part.color));
    });
    object.instanceMatrix.needsUpdate = true;
    if (object.instanceColor) object.instanceColor.needsUpdate = true;
    object.computeBoundingBox();
    object.computeBoundingSphere();
    gl.shadowMap.needsUpdate = true;
    invalidate();
  }, [parts, gl, invalidate]);

  return (
    <instancedMesh
      ref={mesh}
      args={[geometry, material, parts.length]}
      castShadow={first.castShadow}
      receiveShadow
      onClick={event => clickPart(event, parts[event.instanceId ?? -1]?.key, onSelect)}
    />
  );
});

const Labels = memo(function Labels({ labels, onSelect }: { labels: GeometryLayout['labels']; onSelect: (key: string) => void }) {
  const resources = useResources();
  const mesh = useRef<InstancedMesh>(null);
  const geometry = useMemo(
    () =>
      resources.label
        .clone()
        .setAttribute('labelIndex', new InstancedBufferAttribute(new Float32Array(labels.map(l => l.number - 1)), 1)),
    [resources.label, labels],
  );
  useEffect(() => () => geometry.dispose(), [geometry]);
  const invalidate = useThree(s => s.invalidate);

  useLayoutEffect(() => {
    const matrix = new Matrix4();
    labels.forEach((label, i) => mesh.current!.setMatrixAt(i, matrix.makeTranslation(...label.position)));
    mesh.current!.instanceMatrix.needsUpdate = true;
    mesh.current!.computeBoundingSphere();
    invalidate();
  }, [labels, invalidate]);

  return (
    <instancedMesh
      ref={mesh}
      args={[geometry, resources.labelMaterial, labels.length]}
      onClick={event => clickPart(event, labels[event.instanceId ?? -1]?.key, onSelect)}
    />
  );
});

const noop = () => {};
function OutlineBatch({ parts, edges, material }: { parts: ScenePart[]; edges: BufferGeometry; material: Material }) {
  const matrices = useMemo(() => partMatrices(parts), [parts]);
  return (
    <lineSegments material={material} frustumCulled={false} raycast={noop} renderOrder={1}>
      <instancedBufferGeometry instanceCount={parts.length}>
        <bufferAttribute attach="attributes-position" args={[edges.attributes.position.array, 3]} />
        <instancedBufferAttribute attach="attributes-instanceTransform" args={[matrices, 16]} />
      </instancedBufferGeometry>
    </lineSegments>
  );
}

export const InstancedWarehouseParts = memo(function InstancedWarehouseParts({
  geometry,
  selected,
  onSelect,
}: {
  geometry: GeometryLayout;
  selected: ScenePart[];
  onSelect: (key: string) => void;
}) {
  const resources = useResources();
  const batches = useMemo(() => groupParts(geometry.parts), [geometry]);
  const boxes = useMemo(() => selected.filter(p => p.kind === 'box'), [selected]);
  const wheels = useMemo(() => selected.filter(p => p.kind === 'wheel'), [selected]);

  return (
    <>
      {batches.map(parts => (
        <PartBatch key={`${parts[0].kind}:${parts[0].emissive}:${parts[0].castShadow}:${parts.length}`} parts={parts} onSelect={onSelect} />
      ))}
      {!!geometry.labels.length && <Labels labels={geometry.labels} onSelect={onSelect} />}
      {!!boxes.length && <OutlineBatch parts={boxes} edges={resources.boxEdges} material={resources.outline} />}
      {!!wheels.length && <OutlineBatch parts={wheels} edges={resources.wheelEdges} material={resources.outline} />}
    </>
  );
});
