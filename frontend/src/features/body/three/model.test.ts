/// <reference types="node" />
import { readFileSync } from 'node:fs';

import { Mesh, Raycaster, Vector3 } from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { describe, expect, it } from 'vitest';

import { zones } from '../zones';
import { figureHeight, toBodyGeometry, zoneAt, zoneSpot } from './model';

const load = async (figure: 'female' | 'male') => {
  const file = readFileSync(`src/features/body/assets/${figure}.glb`);
  return toBodyGeometry(await new GLTFLoader().parseAsync(new Uint8Array(file).buffer, ''));
};

describe('3D body', () => {
  it.each(['female', 'male'] as const)('stands on the floor at its height (%s)', async (figure) => {
    const box = (await load(figure)).boundingBox!;
    expect(box.min.y).toBeCloseTo(0, 2);
    expect(box.max.y).toBeCloseTo(figureHeight(figure), 2);
    expect(box.min.x).toBeCloseTo(-box.max.x, 2);
  });

  it.each(['female', 'male'] as const)('has every zone, and names it back (%s)', async (figure) => {
    const geometry = await load(figure);
    expect([...(geometry.userData.zones as string[])].sort()).toEqual([...zones].sort());
    const mesh = new Mesh(geometry);
    const raycaster = new Raycaster();
    for (const zone of zones) {
      const { point, normal } = zoneSpot(geometry, zone);
      const out = new Vector3(...normal);
      raycaster.set(new Vector3(...point).addScaledVector(out, 0.002), out.negate());
      const hit = raycaster.intersectObject(mesh)[0]!;
      expect(zoneAt(geometry, hit.point, hit.face!), zone).toBe(zone);
    }
  });

  it('keeps left and right on the right side', async () => {
    const geometry = await load('male');
    for (const zone of zones) {
      if (zone.startsWith('left_')) expect(zoneSpot(geometry, zone).point[0]).toBeGreaterThan(0);
      if (zone.startsWith('right_')) expect(zoneSpot(geometry, zone).point[0]).toBeLessThan(0);
    }
  });
});
