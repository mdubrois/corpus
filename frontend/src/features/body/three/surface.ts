import { Color, Mesh, Raycaster, Vector3, type BufferGeometry } from 'three';

import type { BodyPin, Zone } from '../../../shared/api/types';
import { kindColors, painColors } from '../pinColors';
import { zoneSpot, type Vec3 } from './model';

/** Calm colour for a light pain, hot for a strong one. */
function painColor(intensity: number): Color {
  return new Color(painColors.light).lerp(
    new Color(painColors.strong),
    Math.min(10, intensity) / 10,
  );
}

export type PinLook = { kind: 'symptom'; severity: number } | { kind: keyof typeof kindColors };

export const pinColor = (look: PinLook): Color =>
  look.kind === 'symptom' ? painColor(look.severity) : new Color(kindColors[look.kind]);

/** Pins are saved with a tenth of a millimetre: enough, and short. */
export const round = (value: number) => Math.round(value * 10_000) / 10_000;

export function toPin(point: Vector3, normal: Vector3): BodyPin {
  return {
    position: point.toArray().map(round) as Vec3,
    normal: normal.toArray().map(round) as Vec3,
  };
}

const raycaster = new Raycaster();
const probe = new Mesh();
const fitted = new WeakMap<BufferGeometry, Map<string, BodyPin>>();

/**
 * Where a pin stands on this figure. A saved pin is moved onto the surface along its
 * normal (it may come from the other figure); a zone without a pin, or a pin too far
 * from this body, gets a spot of its zone.
 */
export function fitPin(geometry: BufferGeometry, zone: Zone, pin?: BodyPin | null): BodyPin {
  const key = pin ? `${pin.position.join()}|${pin.normal.join()}` : `zone:${zone}`;
  let known = fitted.get(geometry);
  if (!known) {
    known = new Map();
    fitted.set(geometry, known);
  }
  const cached = known.get(key);
  if (cached) return cached;

  probe.geometry = geometry;
  let result = pin ? cast(new Vector3(...pin.position), new Vector3(...pin.normal), 0.12) : null;
  if (!result) {
    const { point, normal } = zoneSpot(geometry, zone);
    result = toPin(new Vector3(...point), new Vector3(...normal));
  }
  known.set(key, result);
  return result;
}

/** First surface met coming from `distance` away along `direction`, towards `point`. */
function cast(point: Vector3, direction: Vector3, distance: number): BodyPin | null {
  direction.normalize();
  const origin = point.clone().addScaledVector(direction, distance);
  raycaster.set(origin, direction.clone().negate());
  raycaster.far = distance * 2;
  const hit = raycaster.intersectObject(probe, false)[0];
  return hit?.face ? toPin(hit.point, hit.face.normal) : null;
}
