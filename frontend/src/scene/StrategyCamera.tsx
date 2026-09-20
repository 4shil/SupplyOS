import { useLayoutEffect, useMemo, useRef } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import { MapControls } from '@react-three/drei';
import { MOUSE, OrthographicCamera, TOUCH, Vector3 } from 'three';
import type { MapControls as MapControlsImpl } from 'three-stdlib';
import { cameraLimits } from './layout';

interface Flight {
  startedAt: number;
  from: Vector3;
  to: Vector3;
  fromZoom: number;
  toZoom: number;
}

export function StrategyCamera({ focus }: { focus: [number, number, number] }) {
  const controls = useRef<MapControlsImpl>(null);
  const flight = useRef<Flight | null>(null);
  const initialized = useRef(false);
  const boundCenter = useRef(new Vector3(...focus));
  const camera = useThree(s => s.camera);
  const get = useThree(s => s.get);
  const invalidate = useThree(s => s.invalidate);
  const offset = useMemo(() => new Vector3(52, 52, 52), []);
  const [x, y, z] = focus;

  useLayoutEffect(() => {
    const c = controls.current;
    if (!c || !(camera instanceof OrthographicCamera)) return;
    const destination = new Vector3(x, y, z);
    const { size } = get();
    const zoom = Math.max(12, cameraLimits(size.width, size.height, 12).minimumZoom);
    if (!initialized.current) {
      initialized.current = true;
      c.target.copy(destination);
      boundCenter.current.copy(destination);
      camera.position.copy(destination).add(offset);
      camera.zoom = zoom;
      camera.updateProjectionMatrix();
      c.update();
      invalidate();
      return;
    }
    if (boundCenter.current.equals(destination) && !flight.current) return;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    flight.current = {
      startedAt: performance.now() / 1000 - (reduced ? 1.0 : 0),
      from: c.target.clone(),
      to: destination,
      fromZoom: camera.zoom,
      toZoom: zoom,
    };
    c.enabled = false;
    invalidate();
  }, [camera, x, y, z, get, invalidate, offset]);

