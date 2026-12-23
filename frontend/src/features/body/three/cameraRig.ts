import {
  CanvasTexture,
  PMREMGenerator,
  SRGBColorSpace,
  Spherical,
  Vector3,
  type Camera,
  type Mesh,
  type Object3D,
  type Scene,
  type WebGLRenderer,
} from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

import type { BodyPin } from '../../../shared/api/types';
import type { Side } from '../zones';

/** A camera move asked by the page; `at` makes each request unique. */
export type CameraCommand =
  | { type: 'zoomIn' | 'zoomOut' | 'reset'; at: number }
  | { type: 'turn'; side: Side; at: number }
  | { type: 'focus'; at: number };

export const DISTANCE = 3.6;
const MIN_DISTANCE = 0.22;
const MAX_DISTANCE = 4.6;
const ZOOM_STEP = 0.72;
/** How close the camera comes to a focused pin. */
const FOCUS_DISTANCE = 0.5;

/** Size of pins and markers seen from this far: full from 2 m, smaller when closer. */
export const closeUp = (distance: number) => Math.max(0.12, Math.min(1, distance / 2));

export const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

interface Goal {
  theta?: number;
  phi?: number;
  radius?: number;
  target?: Vector3;
}

const offset = new Vector3();
const spherical = new Spherical();
const shift = new Vector3();
const screen = new Vector3();
const facing = new Vector3();
const normal = new Vector3();

/**
 * Orbit camera around the figure: the user turns, zooms and pans it; the page can ask
 * for moves (zoom buttons, front or back, focus on a pin), which ease in unless the
 * user prefers reduced motion. Plain three.js, outside React's render.
 */
export class CameraRig {
  private readonly controls: OrbitControls;
  private goal: Goal = {};
  private height = 1.7;
  side: Side = 'front';

  constructor(
    private readonly camera: Camera,
    element: HTMLElement,
  ) {
    const controls = new OrbitControls(camera, element);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.rotateSpeed = 0.7;
    controls.minDistance = MIN_DISTANCE;
    controls.maxDistance = MAX_DISTANCE;
    controls.minPolarAngle = 0.35;
    controls.maxPolarAngle = Math.PI - 0.45;
    controls.screenSpacePanning = true;
    // Wheel and pinch zoom towards what is pointed at, such as a hand.
    controls.zoomToCursor = true;
    // The user takes over: stop any move the page asked for.
    controls.addEventListener('start', () => {
      this.goal = {};
    });
    this.controls = controls;
  }

  /** Look at the middle of a figure of this height. */
  frame(height: number) {
    this.height = height;
    this.controls.target.set(0, height * 0.52, 0);
    this.controls.update();
  }

  run(command: CameraCommand, focus: BodyPin | null) {
    offset.copy(this.camera.position).sub(this.controls.target);
    const radius = offset.length();
    if (command.type === 'zoomIn') this.goal.radius = Math.max(MIN_DISTANCE, radius * ZOOM_STEP);
    if (command.type === 'zoomOut') this.goal.radius = Math.min(MAX_DISTANCE, radius / ZOOM_STEP);
    if (command.type === 'turn') this.goal.theta = command.side === 'front' ? 0 : Math.PI;
    if (command.type === 'reset') {
      this.setFocused(false);
      this.goal = {
        theta: 0,
        phi: Math.PI / 2 - 0.04,
        radius: DISTANCE,
        target: new Vector3(0, this.height * 0.52, 0),
      };
    }
    if (command.type === 'focus' && focus) {
      this.setFocused(true);
      // A surface that looks towards the body (the palm of a hanging arm) is seen from the
      // front or the back instead, as the body is in the way.
      const [nx, , nz] = focus.normal;
      const inwards = Math.abs(focus.position[0]) > 0.05 && nx * focus.position[0] < -0.2;
      const side = inwards ? (nz < 0 ? Math.PI : 0) : Math.atan2(nx, nz);
      this.goal = {
        theta: inwards || Math.hypot(nx, nz) > 0.2 ? side : undefined,
        radius: Math.min(radius, FOCUS_DISTANCE),
        target: new Vector3(...focus.position),
      };
    }
  }

  private setFocused(value: boolean) {
    // After a focus, zooming towards the pointer would move the orbit centre off the pin.
    this.controls.zoomToCursor = !value;
  }

  /** Once per frame. Returns the side now facing the camera. */
  update(): Side {
    const { camera, controls, goal } = this;
    const ease = reducedMotion() ? 1 : 0.12;
    let moving = false;
    if (goal.target) {
      shift.copy(controls.target);
      controls.target.lerp(goal.target, ease);
      camera.position.add(shift.subVectors(controls.target, shift));
      if (controls.target.distanceTo(goal.target) < 0.002) goal.target = undefined;
      moving = true;
    }
    if (goal.theta !== undefined || goal.phi !== undefined || goal.radius !== undefined) {
      offset.copy(camera.position).sub(controls.target);
      spherical.setFromVector3(offset);
      if (goal.theta !== undefined) {
        const delta = Math.atan2(
          Math.sin(goal.theta - spherical.theta),
          Math.cos(goal.theta - spherical.theta),
        );
        spherical.theta += delta * ease;
        if (Math.abs(delta) < 0.002) goal.theta = undefined;
      }
      if (goal.phi !== undefined) {
        spherical.phi += (goal.phi - spherical.phi) * ease;
        if (Math.abs(goal.phi - spherical.phi) < 0.002) goal.phi = undefined;
      }
      if (goal.radius !== undefined) {
        spherical.radius += (goal.radius - spherical.radius) * ease;
        if (Math.abs(goal.radius - spherical.radius) < 0.002) goal.radius = undefined;
      }
      offset.setFromSpherical(spherical);
      camera.position.copy(controls.target).add(offset);
      moving = true;
    }
    if (moving) camera.lookAt(controls.target);
    // Keep the figure in view however far the user pans.
    const target = controls.target;
    target.x = Math.max(-0.5, Math.min(0.5, target.x));
    target.y = Math.max(0.05, Math.min(this.height, target.y));
    target.z = Math.max(-0.3, Math.min(0.3, target.z));
    controls.update();
    this.side = Math.abs(controls.getAzimuthalAngle()) <= Math.PI / 2 ? 'front' : 'back';
    return this.side;
  }

  /** Moves a page element onto a pin's head; hides it when the pin faces away. */
  pinLabel(element: HTMLElement, pin: BodyPin, lift: number, width: number, height: number) {
    normal.set(...pin.normal).normalize();
    screen.set(...pin.position).addScaledVector(normal, lift);
    facing.copy(this.camera.position).sub(screen).normalize();
    const visible = facing.dot(normal) > -0.1;
    screen.project(this.camera);
    const x = ((screen.x + 1) / 2) * width;
    const y = ((1 - screen.y) / 2) * height;
    element.style.transform = `translate(${x}px, ${y}px)`;
    element.style.opacity = visible && screen.z < 1 ? '1' : '0';
  }

  dispose() {
    this.controls.dispose();
  }
}

/** Soft light for reflections and the night backdrop, made on the device: nothing is
 * downloaded. Returns the cleanup. */
export function lightStudio(gl: WebGLRenderer, scene: Scene): () => void {
  const pmrem = new PMREMGenerator(gl);
  const environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  const background = gradient(512, [
    [0, '#16305a'],
    [0.45, '#0b1a2e'],
    [1, '#03070e'],
  ]);
  scene.environment = environment;
  scene.background = background;
  return () => {
    scene.environment = null;
    scene.background = null;
    environment.dispose();
    background.dispose();
    pmrem.dispose();
  };
}

/** A round gradient drawn on a canvas, as a texture. */
export function gradient(size: number, stops: [number, string][]): CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const context = canvas.getContext('2d');
  if (context) {
    const half = size / 2;
    const fill = context.createRadialGradient(half, half * 1.05, 0, half, half * 1.05, half * 1.4);
    for (const [at, color] of stops) fill.addColorStop(at, color);
    context.fillStyle = fill;
    context.fillRect(0, 0, size, size);
  }
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  return texture;
}

export function setCursor(element: HTMLElement, cursor: string) {
  element.style.cursor = cursor;
}

/** The ring around the selected pin spreads out and fades, every 1.6 s. */
export function pulse(ring: Mesh, seconds: number) {
  const t = (seconds % 1.6) / 1.6;
  ring.scale.setScalar(1 + t * 1.6);
  (ring.material as { opacity: number }).opacity = 0.7 * (1 - t);
}

/** Shows the hover ring where the pointer meets the body. */
export function placeMarker(marker: Object3D, point: Vector3 | null, surfaceNormal?: Vector3) {
  marker.visible = Boolean(point);
  if (!point || !surfaceNormal) return;
  marker.position.copy(point);
  marker.quaternion.setFromUnitVectors(UP, surfaceNormal);
}

export const UP = new Vector3(0, 1, 0);
