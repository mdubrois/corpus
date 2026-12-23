import { useEffect, useState } from 'react';
import type { BufferGeometry } from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

import femaleModel from '../assets/female.glb?url';
import maleModel from '../assets/male.glb?url';
import type { Figure } from '../zones';
import { toBodyGeometry } from './model';

const models: Record<Figure, string> = { female: femaleModel, male: maleModel };
const loaded = new Map<Figure, BufferGeometry>();
const pending = new Map<Figure, Promise<BufferGeometry>>();

function load(figure: Figure): Promise<BufferGeometry> {
  const known = pending.get(figure);
  if (known) return known;
  // A static file of the app itself, not an API call.
  const promise = new GLTFLoader()
    .loadAsync(models[figure])
    .then(toBodyGeometry)
    .then((geometry) => {
      loaded.set(figure, geometry);
      return geometry;
    });
  // A failed download is tried again next time.
  promise.catch(() => pending.delete(figure));
  pending.set(figure, promise);
  return promise;
}

/** The figure's surface, or null while it loads. Downloaded once per visit. */
export function useBodyGeometry(figure: Figure, onError: () => void): BufferGeometry | null {
  const [geometry, setGeometry] = useState<{ figure: Figure; value: BufferGeometry } | null>(null);
  useEffect(() => {
    let active = true;
    load(figure).then(
      (value) => {
        if (active) setGeometry({ figure, value });
      },
      () => {
        if (active) onError();
      },
    );
    return () => {
      active = false;
    };
  }, [figure, onError]);
  return geometry?.figure === figure ? geometry.value : (loaded.get(figure) ?? null);
}
