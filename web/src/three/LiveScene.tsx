import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { Instance, Recipe } from "../api";
import { Model, SkyEnvironment } from "./parts";

const APPROACH_SECONDS = 4.5;

interface Props {
  recipe: Recipe;
  /** instance_id -> event cursor, for placements observed live (these animate). */
  live?: Map<string, number>;
  follow?: boolean;
  onUserOrbit?: () => void;
  onModelError?: (ref: string) => void;
  animate?: boolean;
}

/** One placed instance. Newly observed docking placements fly in and end exactly at the service transform. */
function PlacedInstance({ inst, liveCursor, onDocking, onModelError }: {
  inst: Instance;
  liveCursor?: number;
  onDocking: (id: string, active: boolean, target: THREE.Vector3) => void;
  onModelError?: (ref: string) => void;
}) {
  const g = useRef<THREE.Group>(null);
  const anim = useRef<{ from: THREE.Vector3; fromYaw: number; t: number; cursor: number } | null>(null);
  const handled = useRef<number | undefined>(undefined);
  const target = useMemo(() => new THREE.Vector3(...inst.transform.position), [inst.transform.position]);
  const yaw = THREE.MathUtils.degToRad(inst.transform.yaw_deg);

  useEffect(() => {
    const obj = g.current;
    if (!obj) return;
    if (liveCursor !== undefined && handled.current !== liveCursor) {
      handled.current = liveCursor;
      // fly in from out in the open sky, along the docking direction
      const away = new THREE.Vector3(1, 0, 0).applyAxisAngle(new THREE.Vector3(0, 1, 0), yaw);
      const start = inst.attachment
        ? target.clone().add(away.multiplyScalar(14)).add(new THREE.Vector3(0, 3.5, -4))
        : target.clone().add(new THREE.Vector3(0, 6, 0));
      if (handled.current !== undefined && obj.userData.placed) start.copy(obj.position);
      anim.current = { from: start, fromYaw: obj.userData.placed ? obj.rotation.y : yaw + 0.5, t: 0, cursor: liveCursor };
      obj.position.copy(start);
      if (inst.attachment) onDocking(inst.instance_id, true, target);
    } else if (!anim.current) {
      obj.position.copy(target);
      obj.rotation.set(0, yaw, 0);
    }
    obj.userData.placed = true;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [liveCursor, target, yaw]);

  useFrame((_, dt) => {
    const a = anim.current;
    const obj = g.current;
    if (!a || !obj) return;
    a.t = Math.min(1, a.t + dt / (inst.attachment ? APPROACH_SECONDS : 1.2));
    const k = 1 - Math.pow(1 - a.t, 3);
    obj.position.lerpVectors(a.from, target, k);
    obj.position.y += Math.sin(a.t * Math.PI) * (inst.attachment ? 0.6 : 0);
    obj.rotation.set(0, THREE.MathUtils.lerp(a.fromYaw, yaw, k), 0);
    if (a.t >= 1) {
      obj.position.copy(target);
      obj.rotation.set(0, yaw, 0);
      anim.current = null;
      if (inst.attachment) onDocking(inst.instance_id, false, target);
    }
  });

  return (
    <group ref={g}>
      <Model refId={inst.asset_ref} onError={() => onModelError?.(inst.asset_ref)} />
    </group>
  );
}

function bounds(recipe: Recipe) {
  const box = new THREE.Box3();
  if (!recipe.instances.length) box.setFromCenterAndSize(new THREE.Vector3(0, 0, 0), new THREE.Vector3(8, 4, 8));
  for (const i of recipe.instances) box.expandByPoint(new THREE.Vector3(...i.transform.position));
  box.expandByScalar(3);
  return box;
}

/** Follow demo: frame the berth during an approach, the whole harbor otherwise. */
function FollowCam({ enabled, recipe, docking, controls }: {
  enabled: boolean;
  recipe: Recipe;
  docking: React.RefObject<THREE.Vector3 | null>;
  controls: React.RefObject<any>;
}) {
  const { camera } = useThree();
  const goalPos = useRef(new THREE.Vector3());
  const goalTarget = useRef(new THREE.Vector3());
  useFrame((_, dt) => {
    if (!enabled || !controls.current) return;
    const d = docking.current;
    if (d) {
      goalTarget.current.copy(d).add(new THREE.Vector3(0, 1.2, 0));
      goalPos.current.copy(d).add(new THREE.Vector3(5, 3.2, 9));
    } else {
      const s = bounds(recipe).getBoundingSphere(new THREE.Sphere());
      goalTarget.current.copy(s.center);
      const dist = Math.max(9, s.radius * 1.75);
      goalPos.current.copy(s.center).add(new THREE.Vector3(0.7, 0.45, 1).normalize().multiplyScalar(dist));
    }
    const k = 1 - Math.exp(-dt * 1.6);
    camera.position.lerp(goalPos.current, k);
    controls.current.target.lerp(goalTarget.current, k);
    controls.current.update();
  });
  return null;
}

export default function LiveScene({ recipe, live, follow = false, onUserOrbit, onModelError, animate = true }: Props) {
  const controls = useRef<any>(null);
  const docking = useRef<THREE.Vector3 | null>(null);
  const onDocking = (_id: string, active: boolean, target: THREE.Vector3) => {
    docking.current = active ? target.clone() : null;
  };
  return (
    <Canvas shadows camera={{ position: recipe.camera.position, fov: 42, near: 0.1, far: 2000 }} dpr={[1, 2]}>
      <SkyEnvironment name={recipe.environment} />
      {recipe.instances.map((inst) => (
        <PlacedInstance
          key={inst.instance_id}
          inst={inst}
          liveCursor={animate ? live?.get(inst.instance_id) : undefined}
          onDocking={onDocking}
          onModelError={onModelError}
        />
      ))}
      <OrbitControls
        ref={controls}
        target={recipe.camera.target}
        makeDefault
        enableDamping
        maxPolarAngle={Math.PI * 0.62}
        minDistance={2}
        maxDistance={80}
        onStart={() => onUserOrbit?.()}
      />
      <FollowCam enabled={follow} recipe={recipe} docking={docking} controls={controls} />
    </Canvas>
  );
}
