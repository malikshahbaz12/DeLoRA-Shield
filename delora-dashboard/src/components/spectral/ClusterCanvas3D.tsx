/* eslint-disable jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/no-noninteractive-tabindex -- the canvas is a keyboard-operable widget (role=application): arrows orbit, +/- zoom */
/**
 * ClusterCanvas3D (I-19, lazy chunk): clients in PCA space (PC1-PC3 of the Stage 1 matrix).
 * One InstancedMesh per verdict with its shape (sphere / octahedron / cube / tetrahedron) and the
 * verdict colour from the engine. Optional thin rings mark simulation ground-truth attackers; they
 * never change colours (ADR-006). frameloop="demand": nothing renders while idle; no auto-rotate.
 *
 * The clients stand in a ruled box with the projection's own coordinates on its edges and one scale
 * for the three components. Its three walls are always the ones behind the clients, and a needle
 * from each client to the floor shows how deep in the box it is. The selected client, and the one
 * the reader points at in another chart, are named beside their mark.
 *
 * Keyboard: arrows orbit, + / - zoom. Tab moves on (focus is never trapped).
 */
import { OrbitControls, Html } from "@react-three/drei";
import { Canvas, useFrame, useThree, type ThreeEvent } from "@react-three/fiber";
import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import * as THREE from "three";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";

import { cn } from "../../lib/cn";
import { formatNumber } from "../../lib/format";
import { useReducedMotion } from "../../lib/motion";
import { VERDICTS, VERDICT_ORDER, type Verdict } from "../../lib/verdicts";
import { Readout } from "../charts/PlotParts";
import { VerdictBadge } from "../shared/VerdictBadge";
import {
  axisPlaces,
  farWalls,
  fitDistance,
  frameLines,
  inBox,
  piles,
  PLOT_PX,
  plotBox,
  plotLabels,
  type FarWalls,
  type PlotBox,
  type PlotLabel,
  type Vec3,
} from "./plotFrame";
import {
  axisLabels,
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
  /** The client the reader points at in another chart. */
  pointedId?: string | null;
  onPoint?: ((id: string | null) => void) | undefined;
}

/** A long lens: near and far clients are drawn almost alike, so sizes and distances compare. */
const FOV = 24;
/** The nearest and the farthest the camera goes, for the wheel and the keyboard alike. */
const NEAREST = 3;
const FARTHEST = 28;
/** Where each view looks from; how far away follows from the box and the canvas. */
const DIRECTIONS: Record<ViewPreset, Vec3> = {
  reset: [0.6, 0.34, 0.72],
  top: [0, 0, 1],
  side: [1, 0, 0],
};
/** Room around the box for the ticks and names of its axes, in px. */
const MARGIN_X = 84;
const MARGIN_Y: Record<ViewPreset, number> = { reset: 32, top: 68, side: 68 };
/** How much larger a mark is drawn while the reader points at its client in another chart. */
const POINTED = 1.35;
/** Marks closer than this, in scene units, cover each other from every side. */
const PILE = 0.04;

function geometryFor(verdict: Verdict): THREE.BufferGeometry {
  switch (VERDICTS[verdict].shape) {
    case "sphere":
      return new THREE.SphereGeometry(0.08, 20, 14);
    case "octahedron":
      return new THREE.OctahedronGeometry(0.105);
    case "cube":
      return new THREE.BoxGeometry(0.14, 0.14, 0.14);
    case "tetrahedron":
      return new THREE.TetrahedronGeometry(0.12);
  }
}

const pos = (box: PlotBox, p: ProjectionPoint) => new THREE.Vector3(...inBox(box, p));

function VerdictInstances({
  box,
  verdict,
  points,
  pointedId,
  color,
  onHover,
  onSelect,
}: {
  box: PlotBox;
  verdict: Verdict;
  points: ProjectionPoint[];
  pointedId: string | null;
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
      const size = p.client_id === pointedId ? POINTED : 1;
      m.makeScale(size, size, size).setPosition(pos(box, p));
      mesh.setMatrixAt(i, m);
    });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.computeBoundingSphere();
    invalidate();
  }, [box, points, pointedId, invalidate]);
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

/** Lines between pairs of points, one pixel wide. */
function Lines({ ends, color }: { ends: readonly Vec3[]; color: string }) {
  const geometry = useMemo(
    () => new THREE.BufferGeometry().setFromPoints(ends.map((e) => new THREE.Vector3(...e))),
    [ends],
  );
  useEffect(
    () => () => {
      geometry.dispose();
    },
    [geometry],
  );
  return (
    <lineSegments geometry={geometry} raycast={() => null}>
      <lineBasicMaterial color={color} toneMapped={false} />
    </lineSegments>
  );
}

/**
 * Text at a point of the scene, around it or ending there. It stays under the readout and never
 * leaves the plot.
 */
function Label({ at, end = false, children }: { at: Vec3; end?: boolean; children: ReactNode }) {
  return (
    <Html position={at} zIndexRange={[1, 0]} style={{ pointerEvents: "none" }}>
      <span
        className={cn(
          "absolute -translate-y-1/2 px-1 text-xs whitespace-nowrap",
          end ? "right-0" : "-translate-x-1/2",
        )}
      >
        {children}
      </span>
    </Html>
  );
}

/** The walls behind the clients for where the camera is now; changes only when a wall does. */
function useFarWalls(): FarWalls {
  const camera = useThree((s) => s.camera);
  const read = () => farWalls(camera.position.toArray());
  const [far, setFar] = useState(read);
  useFrame(() => {
    const next = read();
    setFar((was) =>
      was.along === next.along && was.walls.every((w, i) => w === next.walls[i]) ? was : next,
    );
  });
  return far;
}

function Frame({
  box,
  points,
  labels,
  colors,
}: {
  box: PlotBox;
  points: readonly ProjectionPoint[];
  labels: [string, string, string];
  colors: ClusterColors;
}) {
  const far = useFarWalls();
  const lines = useMemo(() => frameLines(box, far.walls), [box, far.walls]);
  const axes = useMemo(() => axisPlaces(box, far.walls), [box, far.walls]);
  const ticks = useMemo(() => axes.flatMap((a) => a.ticks.flatMap((t) => [t.from, t.to])), [axes]);
  const needles = useMemo(() => {
    const floor = far.walls[1] * box.half[1];
    return points.flatMap((p): Vec3[] => {
      const [x, y, z] = inBox(box, p);
      return [
        [x, y, z],
        [x, floor, z],
      ];
    });
  }, [box, far.walls, points]);
  return (
    <>
      <Lines ends={lines.grid} color={colors.border} />
      <Lines ends={lines.zero} color={colors.borderStrong} />
      <Lines ends={lines.edges} color={colors.muted} />
      <Lines ends={ticks} color={colors.muted} />
      <Lines ends={needles} color={colors.borderStrong} />
      {labels.map(
        (label, i) =>
          i !== far.along && (
            <group key={label}>
              {axes[i]?.ticks.map((t) => (
                <Label key={t.value} at={t.at} end={i === 1}>
                  <span className="tabular text-ink-muted">
                    {formatNumber(t.value, box.axes[i]?.decimals ?? 1)}
                  </span>
                </Label>
              ))}
              <Label at={axes[i]?.name ?? [0, 0, 0]} end={i === 1}>
                <span className="font-medium text-ink">{label}</span>
              </Label>
            </group>
          ),
      )}
    </>
  );
}

/** A name or a count over a mark, outlined in the ground's colour so that lines do not cross it. */
function MarkLabel({ at, label }: { at: Vec3; label: PlotLabel }) {
  return (
    <Html position={at} zIndexRange={[2, 2]} style={{ pointerEvents: "none" }}>
      <span
        className={cn(
          "absolute bottom-3.5 -translate-x-1/2 text-xs font-medium whitespace-nowrap text-ink",
          "[paint-order:stroke_fill] [-webkit-text-stroke:4px_var(--ds-surface)]",
          label.kind === "name" && "font-mono",
        )}
        data-testid={label.kind === "name" ? "client-name" : "pile"}
      >
        {label.text}
      </span>
    </Html>
  );
}

function Controls({ handle, box }: { handle: React.Ref<ClusterCanvasHandle>; box: PlotBox }) {
  const ref = useRef<OrbitControlsImpl>(null);
  const { camera, invalidate, size } = useThree();
  const reduced = useReducedMotion();
  const view = useCallback(
    (preset: ViewPreset) => {
      const tan = Math.tan((FOV * Math.PI) / 360);
      const inner = (px: number, margin: number) => Math.max(0.4, 1 - (2 * margin) / px);
      const distance = fitDistance(
        DIRECTIONS[preset],
        box.half,
        tan * (size.width / size.height) * inner(size.width, MARGIN_X),
        tan * inner(size.height, MARGIN_Y[preset]),
      );
      camera.position.set(...DIRECTIONS[preset]).setLength(distance);
      camera.up.set(0, 1, 0);
      camera.lookAt(0, 0, 0);
      ref.current?.target.set(0, 0, 0);
      ref.current?.update();
      invalidate();
    },
    [box.half, camera, invalidate, size.height, size.width],
  );
  useImperativeHandle(handle, () => ({ view }));
  // Once, when the plot appears: after that the camera is the reader's.
  const first = useRef(true);
  useLayoutEffect(() => {
    if (first.current) view("reset");
    first.current = false;
  }, [view]);
  return (
    <OrbitControls
      ref={ref}
      makeDefault
      enableDamping={!reduced} // the glide after the pointer lets go
      dampingFactor={0.12}
      minDistance={NEAREST}
      maxDistance={FARTHEST}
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
      s.radius = Math.max(NEAREST, s.radius * 0.9);
      break;
    case "-":
    case "_":
      s.radius = Math.min(FARTHEST, s.radius / 0.9);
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
    { projection, colors, selectedId, onSelect, attackers, topScores, pointedId = null, onPoint },
    handle,
  ) {
    const box = useMemo(() => plotBox(projection.points), [projection.points]);
    const byVerdict = useMemo(() => instancesByVerdict(projection.points), [projection.points]);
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
    // Its own pointer has the readout, which names the client already.
    const outside = hover === null ? pointedId : null;
    const selected = projection.points.find((p) => p.client_id === selectedId);
    const hidden = useMemo(
      () =>
        piles(
          projection.points.map((p) => inBox(box, p)),
          PILE,
        ),
      [box, projection.points],
    );
    const labelled = plotLabels(
      projection.points.map((p) => p.client_id),
      hidden,
      new Set([selectedId, outside].filter((id) => id !== null)),
    );
    const truth = attackers ? projection.points.filter((p) => attackers.has(p.client_id)) : [];

    const onHover = (p: ProjectionPoint | null, e?: ThreeEvent<PointerEvent>) => {
      const rect = wrap.current?.getBoundingClientRect();
      onPoint?.(p?.client_id ?? null);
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
        // Its own stacking context: the labels of the scene must not rise over the page's top bar.
        className="relative isolate w-full overflow-hidden rounded-sm"
        style={{ height: PLOT_PX }}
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
          camera={{ position: DIRECTIONS.reset, fov: FOV, near: 0.1, far: 100 }}
          onPointerMissed={() => {
            setHover(null);
          }}
        >
          <color attach="background" args={[colors.surface]} />
          <Frame box={box} points={projection.points} labels={labels} colors={colors} />
          {VERDICT_ORDER.map((v) => (
            <VerdictInstances
              key={v}
              box={box}
              verdict={v}
              points={byVerdict[v]}
              pointedId={outside}
              color={colorOf[v]}
              onHover={onHover}
              onSelect={onSelect}
            />
          ))}
          {truth.map((p) => (
            <Ring
              key={p.client_id}
              at={pos(box, p)}
              radius={0.15}
              width={0.014}
              color={colors.text}
            />
          ))}
          {selected && (
            <Ring at={pos(box, selected)} radius={0.19} width={0.03} color={colors.accent} />
          )}
          {labelled.map((label) => {
            const p = projection.points.find((q) => q.client_id === label.id);
            return p && <MarkLabel key={label.id} at={inBox(box, p)} label={label} />;
          })}
          <Controls handle={handle} box={box} />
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
