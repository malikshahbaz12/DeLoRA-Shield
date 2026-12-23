/* eslint-disable jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/no-noninteractive-tabindex -- the canvas is a keyboard-operable widget (role=application): arrows orbit, +/- zoom */
/**
 * ClusterCanvas3D (I-19, lazy chunk): clients in PCA space (PC1-PC3 of the Stage 1 matrix).
 * One InstancedMesh per verdict with its shape (sphere / octahedron / cube / tetrahedron) and the
 * verdict colour from the engine. Optional thin rings mark simulation ground-truth attackers; they
 * never change colours (ADR-006). frameloop="demand": nothing renders while idle; no auto-rotate.
 * Keyboard: arrows orbit, + / - zoom. Tab moves on (focus is never trapped).
 */
import { OrbitControls, Html } from "@react-three/drei";
import { Canvas, useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import { forwardRef, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";

import { useReducedMotion } from "../../lib/motion";
import { VERDICTS, VERDICT_ORDER, type Verdict } from "../../lib/verdicts";
import { Readout } from "../charts/PlotParts";
import { VerdictBadge } from "../shared/VerdictBadge";
import {
  axisLabels,
  coord,
  instancesByVerdict,
  type Projection,
  type ProjectionPoint,
} from "./projection";

export type ViewPreset = "reset" | "top" | "side";

export interface ClusterCanvasHandle {
  view: (preset: ViewPreset) => void;
}

export interface ClusterColors {
  text: string;
  muted: string;
  border: string;
  borderStrong: string;
  surface: string;
  accent: string;
  allow: string;
  quarantine: string;
  block: string;
  reject: string;
}

export interface ClusterCanvas3DProps {
  projection: Projection;
  colors: ClusterColors;
  selectedId: string | null;
  onSelect: (id: string) => void;
  attackers: Set<string> | null;
  topScores: (id: string) => string;
}

const SCALE = 1.6;
const POSITIONS: Record<ViewPreset, [number, number, number]> = {
  reset: [3.2, 2.4, 3.6],
  top: [0, 0, 5],
  side: [5, 0, 0],
};

function geometryFor(verdict: Verdict): THREE.BufferGeometry {
  switch (VERDICTS[verdict].shape) {
    case "sphere":
      return new THREE.SphereGeometry(0.07, 16, 12);
    case "octahedron":
      return new THREE.OctahedronGeometry(0.09);
    case "cube":
      return new THREE.BoxGeometry(0.12, 0.12, 0.12);
    case "tetrahedron":
      return new THREE.TetrahedronGeometry(0.1);
  }
}

const pos = (p: ProjectionPoint) =>
  new THREE.Vector3(coord(p, 0) * SCALE, coord(p, 1) * SCALE, coord(p, 2) * SCALE);

function VerdictInstances({
  verdict,
  points,
  color,
  onHover,
  onSelect,
}: {
  verdict: Verdict;
  points: ProjectionPoint[];
  color: string;
  onHover: (p: ProjectionPoint | null, e?: ThreeEvent<PointerEvent>) => void;
  onSelect: (id: string) => void;
}) {
  const ref = useRef<THREE.InstancedMesh>(null);
  const geometry = useMemo(() => geometryFor(verdict), [verdict]);
  const invalidate = useThree((s) => s.invalidate);
  useLayoutEffect(() => {
    const mesh = ref.current;
    if (!mesh) return;
    const m = new THREE.Matrix4();
    points.forEach((p, i) => {
      m.setPosition(pos(p));
      mesh.setMatrixAt(i, m);
    });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.computeBoundingSphere();
    invalidate();
  }, [points, invalidate]);
  if (points.length === 0) return null;
  return (
    <instancedMesh
      ref={ref}
      args={[geometry, undefined, points.length]}
      name={`instances-${verdict}`}
      onPointerMove={(e) => {
        e.stopPropagation();
        const p = e.instanceId === undefined ? undefined : points[e.instanceId];
        onHover(p ?? null, e);
      }}
      onPointerOut={() => {
        onHover(null);
      }}
      onClick={(e) => {
        e.stopPropagation();
        const p = e.instanceId === undefined ? undefined : points[e.instanceId];
        if (p) onSelect(p.client_id);
      }}
    >
      {/* Flat, unlit colour: each mark is exactly its verdict token (no lighting tint). */}
      <meshBasicMaterial color={color} toneMapped={false} />
    </instancedMesh>
  );
}

function Ring({
  at,
  radius,
  color,
  width,
}: {
  at: THREE.Vector3;
  radius: number;
  color: string;
  width: number;
}) {
  const camera = useThree((s) => s.camera);
  const ref = useRef<THREE.Mesh>(null);
  useFrame(() => {
    ref.current?.quaternion.copy(camera.quaternion);
  });
  return (
    <mesh ref={ref} position={at}>
      <ringGeometry args={[radius, radius + width, 32]} />
      <meshBasicMaterial color={color} side={THREE.DoubleSide} toneMapped={false} />
    </mesh>
  );
}

function Axes({ labels, colors }: { labels: [string, string, string]; colors: ClusterColors }) {
  const L = SCALE * 1.1;
  const axes: [THREE.Vector3, string][] = [
    [new THREE.Vector3(L, 0, 0), labels[0]],
    [new THREE.Vector3(0, L, 0), labels[1]],
    [new THREE.Vector3(0, 0, L), labels[2]],
  ];
  const grid = useMemo(() => {
    const g = new THREE.GridHelper(SCALE * 2, 8, colors.borderStrong, colors.border);
    g.rotation.x = Math.PI / 2; // PC1-PC2 plane
    return g;
  }, [colors.border, colors.borderStrong]);
  return (
    <>
      <primitive object={grid} />
      {axes.map(([end, label]) => (
        <group key={label}>
          <line>
            <bufferGeometry
              attach="geometry"
              onUpdate={(g) => g.setFromPoints([end.clone().negate(), end])}
            />
            <lineBasicMaterial attach="material" color={colors.muted} />
          </line>
          {/* Past the end of its axis and on the panel's own ground, so no line crosses the text. */}
          <Html
            position={end.clone().multiplyScalar(1.08)}
            center
            style={{ pointerEvents: "none" }}
          >
            <span
              style={{
                color: colors.muted,
                background: colors.surface,
                padding: "0 4px",
                fontSize: 12,
                whiteSpace: "nowrap",
                fontFamily: "var(--font-mono)",
              }}
            >
              {label}
            </span>
          </Html>
        </group>
      ))}
    </>
  );
}

function Controls({ handle }: { handle: React.Ref<ClusterCanvasHandle> }) {
  const ref = useRef<OrbitControlsImpl>(null);
  const { camera, invalidate } = useThree();
  const reduced = useReducedMotion();
  useImperativeHandle(handle, () => ({
    view: (preset) => {
      camera.position.set(...POSITIONS[preset]);
      camera.up.set(0, 1, 0);
      ref.current?.target.set(0, 0, 0);
      ref.current?.update();
      invalidate();
    },
  }));
  return (
    <OrbitControls
      ref={ref}
      makeDefault
      enableDamping={!reduced} // the glide after the pointer lets go
      dampingFactor={0.12}
      minDistance={1.5}
      maxDistance={12}
    />
  );
}

/** Keyboard orbit/zoom applied to the camera around the origin. */
function orbitCamera(camera: THREE.Camera, key: string): boolean {
  const s = new THREE.Spherical().setFromVector3(camera.position);
  const step = Math.PI / 24;
  switch (key) {
    case "ArrowLeft":
      s.theta -= step;
      break;
    case "ArrowRight":
      s.theta += step;
      break;
    case "ArrowUp":
      s.phi = Math.max(0.05, s.phi - step);
      break;
    case "ArrowDown":
      s.phi = Math.min(Math.PI - 0.05, s.phi + step);
      break;
    case "+":
    case "=":
      s.radius = Math.max(1.5, s.radius * 0.9);
      break;
    case "-":
    case "_":
      s.radius = Math.min(12, s.radius / 0.9);
      break;
    default:
      return false;
  }
  camera.position.setFromSpherical(s);
  camera.lookAt(0, 0, 0);
  return true;
}

function KeyBridge({ register }: { register: (fn: (key: string) => boolean) => void }) {
  const { camera, invalidate, controls } = useThree();
  useLayoutEffect(() => {
    register((key) => {
      const done = orbitCamera(camera, key);
      if (done) {
        (controls as OrbitControlsImpl | null)?.update();
        invalidate();
      }
      return done;
    });
  }, [camera, invalidate, controls, register]);
  return null;
}

const ClusterCanvas3D = forwardRef<ClusterCanvasHandle, ClusterCanvas3DProps>(
  function ClusterCanvas3D(
    { projection, colors, selectedId, onSelect, attackers, topScores },
    handle,
  ) {
    const groups = useMemo(() => instancesByVerdict(projection.points), [projection.points]);
    const labels = axisLabels(projection);
    const [hover, setHover] = useState<{
      p: ProjectionPoint;
      x: number;
      y: number;
      width: number;
    } | null>(null);
    const wrap = useRef<HTMLDivElement>(null);
    const keyFn = useRef<((key: string) => boolean) | null>(null);
    const colorOf: Record<Verdict, string> = {
      ALLOW: colors.allow,
      QUARANTINE: colors.quarantine,
      BLOCK: colors.block,
      REJECT: colors.reject,
    };
    const selected = projection.points.find((p) => p.client_id === selectedId);
    const truth = attackers ? projection.points.filter((p) => attackers.has(p.client_id)) : [];

    const onHover = (p: ProjectionPoint | null, e?: ThreeEvent<PointerEvent>) => {
      const rect = wrap.current?.getBoundingClientRect();
      setHover(
        p && e && rect
          ? {
              p,
              x: e.nativeEvent.clientX - rect.left,
              y: e.nativeEvent.clientY - rect.top,
              width: rect.width,
            }
          : null,
      );
    };

    return (
      <div
        ref={wrap}
        className="relative h-[500px] w-full rounded-sm"
        role="application"
        aria-label={`3D client clusters, ${labels.join(", ")}. Arrow keys orbit, plus and minus zoom.`}
        tabIndex={0}
        data-testid="cluster-3d"
        onKeyDown={(e) => {
          if (keyFn.current?.(e.key)) e.preventDefault();
        }}
      >
        <Canvas
          frameloop="demand"
          dpr={[1, 2]}
          camera={{ position: POSITIONS.reset, fov: 45, near: 0.1, far: 100 }}
          onPointerMissed={() => {
            setHover(null);
          }}
        >
          <color attach="background" args={[colors.surface]} />
          <Axes labels={labels} colors={colors} />
          {VERDICT_ORDER.map((v) => (
            <VerdictInstances
              key={v}
              verdict={v}
              points={groups[v]}
              color={colorOf[v]}
              onHover={onHover}
              onSelect={onSelect}
            />
          ))}
          {truth.map((p) => (
            <Ring key={p.client_id} at={pos(p)} radius={0.13} width={0.012} color={colors.text} />
          ))}
          {selected && (
            <Ring at={pos(selected)} radius={0.17} width={0.025} color={colors.accent} />
          )}
          <Controls handle={handle} />
          <KeyBridge
            register={(fn) => {
              keyFn.current = fn;
            }}
          />
        </Canvas>
        {hover && (
          <Readout x={hover.x} y={Math.max(0, hover.y - 24)} width={hover.width}>
            <span className="flex items-center justify-between gap-4">
              <span className="font-mono font-medium">{hover.p.client_id}</span>
              <VerdictBadge verdict={hover.p.verdict} size="sm" />
            </span>
            {attackers?.has(hover.p.client_id) === true && (
              <span className="block">Ground truth: attacker</span>
            )}
            <span className="mt-1 block text-xs text-ink-muted">
              {topScores(hover.p.client_id)}
            </span>
          </Readout>
        )}
      </div>
    );
  },
);

export default ClusterCanvas3D;
