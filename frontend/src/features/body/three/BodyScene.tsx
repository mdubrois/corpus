import { Canvas, useFrame, useThree, type ThreeEvent } from '@react-three/fiber';
import { useEffect, useMemo, useRef, useState, type RefObject } from 'react';
import {
  ACESFilmicToneMapping,
  AdditiveBlending,
  BackSide,
  Color,
  DoubleSide,
  Quaternion,
  Vector3,
  type Group,
  type Mesh,
} from 'three';

import type { BodyPin, Zone } from '../../../shared/api/types';
import type { Figure, Side } from '../zones';
import {
  CameraRig,
  closeUp,
  DISTANCE,
  gradient,
  lightStudio,
  placeMarker,
  pulse,
  reducedMotion,
  setCursor,
  UP,
  type CameraCommand,
} from './cameraRig';
import { figureHeight, zoneAt } from './model';
import { fitPin, pinColor, toPin, type PinLook } from './surface';
import { useBodyGeometry } from './useBodyGeometry';

export type { CameraCommand } from './cameraRig';

export interface ScenePin {
  id: string;
  zone: Zone;
  look: PinLook;
  pin?: BodyPin | null;
}

export interface Selection {
  zone: Zone;
  /** Exact spot; without it, the pin stands on the zone. */
  pin?: BodyPin | null;
  /** The entry shown, when the selection is a saved pin. */
  entryId?: string;
}

interface SceneProps {
  figure: Figure;
  pins: ScenePin[];
  selection: Selection;
  command: CameraCommand | null;
  /** Page element that follows the selected pin on screen. */
  label: RefObject<HTMLDivElement | null>;
  onPick: (selection: Selection) => void;
  onSideChange: (side: Side) => void;
  /** Called once the figure is drawn (its model takes a moment to download). */
  onReady: (ready: boolean) => void;
  /** Called when the figure's model cannot be loaded. */
  onError: () => void;
}

const NEEDLE = 0.055;
const WHITE = new Color('#ffffff');
const spot = new Vector3();

/** The digital twin in 3D: a liquid-glass figure to turn around and pin entries on. */
export default function BodyScene(props: SceneProps) {
  return (
    <Canvas
      dpr={[1, 2]}
      camera={{ position: [0, 1.05, DISTANCE], fov: 30, near: 0.05, far: 40 }}
      gl={{ antialias: true, powerPreference: 'high-performance' }}
      onCreated={({ gl }) => {
        gl.toneMapping = ACESFilmicToneMapping;
        gl.toneMappingExposure = 1.05;
      }}
    >
      <Stage {...props} />
    </Canvas>
  );
}

function Stage({
  figure,
  pins,
  selection,
  command,
  label,
  onPick,
  onSideChange,
  onReady,
  onError,
}: SceneProps) {
  const geometry = useBodyGeometry(figure, onError);
  useEffect(() => onReady(Boolean(geometry)), [geometry, onReady]);
  const { gl, scene } = useThree();
  useEffect(() => lightStudio(gl, scene), [gl, scene]);

  // Saved pins, fitted to the surface of the figure on screen.
  const placed = useMemo(
    () => (geometry ? pins.map((p) => ({ ...p, at: fitPin(geometry, p.zone, p.pin) })) : []),
    [geometry, pins],
  );
  const selected = useMemo(() => {
    if (!geometry) return null;
    const saved = placed.find((p) => p.id === selection.entryId);
    return saved?.at ?? fitPin(geometry, selection.zone, selection.pin);
  }, [geometry, placed, selection]);
  const look = pins.find((p) => p.id === selection.entryId)?.look;

  const hover = useRef<Group>(null);
  const pick = (event: ThreeEvent<MouseEvent>) => {
    event.stopPropagation();
    if (event.delta > 6 || !event.face || !geometry) return; // a drag to turn, not a click
    const pin = toPin(event.point, event.face.normal);
    onPick({ zone: zoneAt(geometry, event.point, event.face), pin });
  };

  return (
    <>
      <Controls
        figure={figure}
        command={command}
        focus={selected}
        label={label}
        onSideChange={onSideChange}
      />
      <ambientLight intensity={0.35} />
      <directionalLight position={[2, 4, 3]} intensity={1.4} color="#dfe9ff" />
      <directionalLight position={[-3, 2, -2]} intensity={0.9} color="#8fb2ff" />
      <pointLight position={[0, 0.25, 0.6]} intensity={1.2} color="#9cc0ff" distance={3} />
      <Platform />
      {geometry && (
        <>
          {/* Inner glow, seen through the glass. */}
          <mesh geometry={geometry}>
            <meshBasicMaterial
              color="#3a66d6"
              side={BackSide}
              transparent
              opacity={0.14}
              depthWrite={false}
              blending={AdditiveBlending}
            />
          </mesh>
          <mesh
            geometry={geometry}
            onClick={pick}
            onPointerMove={(event) => {
              if (hover.current && event.face) {
                placeMarker(hover.current, event.point, event.face.normal);
                hover.current.scale.setScalar(closeUp(event.distance));
              }
            }}
            onPointerOut={() => {
              if (hover.current) placeMarker(hover.current, null);
            }}
          >
            <meshPhysicalMaterial
              color="#eef4ff"
              roughness={0.06}
              metalness={0}
              transmission={1}
              thickness={0.3}
              ior={1.42}
              attenuationColor="#86a8ff"
              attenuationDistance={1.6}
              clearcoat={1}
              clearcoatRoughness={0.06}
              iridescence={1}
              iridescenceIOR={1.3}
              iridescenceThicknessMinimum={120}
              iridescenceThicknessMaximum={420}
              sheen={0.25}
              sheenColor="#a9c6ff"
              envMapIntensity={1.6}
            />
          </mesh>
          <group ref={hover} visible={false}>
            <mesh rotation-x={-Math.PI / 2} position-y={0.002}>
              <ringGeometry args={[0.012, 0.017, 32]} />
              <meshBasicMaterial color="#ffffff" transparent opacity={0.75} depthWrite={false} />
            </mesh>
          </group>
          {placed.map((p) =>
            p.id === selection.entryId ? null : (
              <Pin
                key={p.id}
                at={p.at}
                color={pinColor(p.look)}
                onClick={() => onPick({ zone: p.zone, pin: p.pin, entryId: p.id })}
              />
            ),
          )}
          {selected && <Pin at={selected} color={look ? pinColor(look) : WHITE} selected />}
        </>
      )}
    </>
  );
}

/** Push pin: a fine metal needle with a glossy head, standing out of the surface. */
function Pin({
  at,
  color,
  selected = false,
  onClick,
}: {
  at: BodyPin;
  color: Color;
  selected?: boolean;
  onClick?: () => void;
}) {
  const quaternion = useMemo(
    () => new Quaternion().setFromUnitVectors(UP, new Vector3(...at.normal).normalize()),
    [at],
  );
  const halo = useRef<Mesh>(null);
  const { gl } = useThree();
  const group = useRef<Group>(null);
  useFrame(({ camera, clock }) => {
    // Smaller when the camera is close, so a fingertip is not hidden under its pin.
    const own = group.current;
    own?.scale.setScalar(closeUp(camera.position.distanceTo(own.position)));
    if (halo.current && !reducedMotion()) pulse(halo.current, clock.elapsedTime);
  });
  return (
    <group
      ref={group}
      position={at.position}
      quaternion={quaternion}
      onClick={(event) => {
        if (!onClick) return;
        event.stopPropagation();
        onClick();
      }}
      onPointerOver={() => {
        if (onClick) setCursor(gl.domElement, 'pointer');
      }}
      onPointerOut={() => setCursor(gl.domElement, '')}
    >
      <mesh position-y={NEEDLE / 2}>
        <cylinderGeometry args={[0.0016, 0.0016, NEEDLE, 8]} />
        <meshStandardMaterial color="#eef3ff" metalness={0.9} roughness={0.25} />
      </mesh>
      <mesh position-y={NEEDLE}>
        <sphereGeometry args={[selected ? 0.016 : 0.012, 32, 16]} />
        <meshPhysicalMaterial
          color={color}
          emissive={color}
          emissiveIntensity={selected ? 0.7 : 0.45}
          roughness={0.1}
          clearcoat={1}
          clearcoatRoughness={0.05}
        />
      </mesh>
      {/* A larger invisible head, easier to hit with a finger. */}
      <mesh position-y={NEEDLE} visible={false}>
        <sphereGeometry args={[0.03, 8, 8]} />
      </mesh>
      {selected && (
        <mesh ref={halo} rotation-x={-Math.PI / 2} position-y={0.001}>
          <ringGeometry args={[0.016, 0.022, 40]} />
          <meshBasicMaterial
            color={color}
            transparent
            opacity={0.7}
            depthWrite={false}
            side={DoubleSide}
          />
        </mesh>
      )}
    </group>
  );
}

/** Glowing rings the figure stands on. */
function Platform() {
  const glow = useMemo(
    () =>
      gradient(256, [
        [0, 'rgba(120,160,255,0.55)'],
        [0.4, 'rgba(80,120,230,0.18)'],
        [0.7, 'rgba(60,90,200,0)'],
      ]),
    [],
  );
  useEffect(() => () => glow.dispose(), [glow]);
  return (
    <group rotation-x={-Math.PI / 2} position-y={0.001}>
      <mesh>
        <planeGeometry args={[1.6, 1.6]} />
        <meshBasicMaterial map={glow} transparent depthWrite={false} blending={AdditiveBlending} />
      </mesh>
      {[0.36, 0.52, 0.7].map((radius, index) => (
        <mesh key={radius}>
          <ringGeometry args={[radius, radius + 0.004, 96]} />
          <meshBasicMaterial
            color="#8fb2ff"
            transparent
            opacity={0.4 - index * 0.11}
            depthWrite={false}
          />
        </mesh>
      ))}
    </group>
  );
}

function Controls({
  figure,
  command,
  focus,
  label,
  onSideChange,
}: {
  figure: Figure;
  command: CameraCommand | null;
  focus: BodyPin | null;
  label: RefObject<HTMLDivElement | null>;
  onSideChange: (side: Side) => void;
}) {
  const { camera, gl, size } = useThree();
  const [rig] = useState(() => new CameraRig(camera, gl.domElement));
  useEffect(() => () => rig.dispose(), [rig]);
  useEffect(() => rig.frame(figureHeight(figure)), [rig, figure]);

  // Only a new command moves the camera, not a new focus.
  const focusRef = useRef(focus);
  useEffect(() => {
    focusRef.current = focus;
  }, [focus]);
  useEffect(() => {
    if (command) rig.run(command, focusRef.current);
  }, [rig, command]);

  useFrame(() => {
    const before = rig.side;
    if (rig.update() !== before) onSideChange(rig.side);
    if (label.current && focus) {
      const lift = NEEDLE * closeUp(camera.position.distanceTo(spot.set(...focus.position)));
      rig.pinLabel(label.current, focus, lift, size.width, size.height);
    }
  });
  return null;
}
