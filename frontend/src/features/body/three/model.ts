import { Vector3, type BufferGeometry, type Face, type Mesh } from 'three';
import type { GLTF } from 'three/examples/jsm/loaders/GLTFLoader.js';

import type { Zone } from '../../../shared/api/types';
import { currentZone } from '../zones';
import type { Figure } from '../zones';

/** Model space, in metres: y up, feet at y = 0, the figure faces +z, so its left is +x.
 * Pins are saved in this space, so it must not change once pins exist. */
export type Vec3 = [number, number, number];

/** Where the camera looks and how high the figure is. */
export const figureHeight = (figure: Figure) => (figure === 'female' ? 1.66 : 1.76);

/** The mesh of a loaded body model, ready to draw and to pin on. Each vertex carries its
 * anatomical zone (see scripts/export_body.py). */
export function toBodyGeometry({ scene }: GLTF): BufferGeometry {
  const mesh = scene.getObjectByProperty('type', 'Mesh') as Mesh | undefined;
  if (!mesh) throw new Error('No mesh in the body model');
  const { geometry } = mesh;
  geometry.userData.zones = mesh.userData.zones;
  geometry.computeBoundingBox();
  geometry.computeBoundingSphere();
  return geometry;
}

// ---------------------------------------------------------------- zones

const corner = new Vector3();

/** Anatomical zone at a point of a face of the body: that of its nearest corner. */
export function zoneAt(geometry: BufferGeometry, point: Vector3, face: Face): Zone {
  const position = geometry.getAttribute('position');
  let best = face.a;
  let bestDistance = Infinity;
  for (const index of [face.a, face.b, face.c]) {
    const d = corner.fromBufferAttribute(position, index).distanceToSquared(point);
    if (d < bestDistance) {
      bestDistance = d;
      best = index;
    }
  }
  const zones = geometry.userData.zones as Zone[];
  return zones[geometry.getAttribute('_zone').getX(best)]!;
}

/** The side a zone is best seen from, for the spot that stands for it. */
export function zoneFacing(zone: Zone): Vec3 {
  const x = zone.startsWith('left') ? 1 : -1;
  const has = (pattern: RegExp) => pattern.test(zone);
  if (has(/palmar|palm$|thenar|anterior_wrist|anterior_forearm/)) return [-x, 0, 0.3];
  if (has(/plantar|sole|heel|arch|metatarsal/)) return [0, -1, 0];
  if (has(/foot_dorsum|_toe_dorsal|longitudinal/)) return [0, 1, 0.3];
  if (has(/occipital|mastoid|nape|scapular|vertebral|sacral|lumbar|back|buttock|gluteal|coccy/)) {
    return [0, 0, -1];
  }
  if (has(/posterior|popliteal|sural|auscultation|anal|cleft/)) return [0, 0, -1];
  if (has(/temporal|ear|hip|shoulder|lateral|jaw|parotid|dorsum|dorsal|thumb|index/)) {
    return [x, 0, 0.3];
  }
  if (has(/medial|elbow|ulnar|middle|ring|little/)) return [x, 0, -0.4];
  if (zone === 'perineal_region' || has(/urogenital/)) return [0, -1, 0];
  return [0, 0, 1];
}

/** A spot of the zone on the body's surface: the most central one seen from its side. */
export function zoneSpot(geometry: BufferGeometry, zone: Zone): { point: Vec3; normal: Vec3 } {
  const position = geometry.getAttribute('position');
  const normals = geometry.getAttribute('normal');
  const ids = geometry.getAttribute('_zone');
  const id = (geometry.userData.zones as Zone[]).indexOf(currentZone(zone));
  const members: number[] = [];
  const centre = new Vector3();
  for (let v = 0; v < position.count; v++) {
    if (ids.getX(v) !== id) continue;
    members.push(v);
    centre.add(corner.fromBufferAttribute(position, v));
  }
  centre.divideScalar(members.length);

  const facing = new Vector3(...zoneFacing(currentZone(zone))).normalize();
  const offset = new Vector3();
  let best = members[0]!;
  let bestScore = Infinity;
  for (const v of members) {
    offset.fromBufferAttribute(position, v).sub(centre);
    // Away from the line of sight through the centre; surfaces turned away come last.
    const turned = corner.fromBufferAttribute(normals, v).dot(facing) < 0.4 ? 1 : 0;
    const score = offset.projectOnPlane(facing).length() + turned;
    if (score < bestScore) {
      bestScore = score;
      best = v;
    }
  }
  return {
    point: new Vector3().fromBufferAttribute(position, best).toArray(),
    normal: new Vector3().fromBufferAttribute(normals, best).toArray(),
  };
}
