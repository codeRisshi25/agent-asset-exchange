import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { Anchor, Transform } from "../api";
import { loadModel } from "./thumbs";

/** Loads a GLB by immutable ref and renders an independent clone. */
export function Model({ refId, onLoaded, onError }: {
  refId: string;
  onLoaded?: (obj: THREE.Object3D) => void;
  onError?: (e: unknown) => void;
}) {
  const [obj, setObj] = useState<THREE.Object3D | null>(null);
  useEffect(() => {
    let alive = true;
    loadModel(refId).then(
      (g) => {
        if (!alive) return;
        const c = g.clone(true);
        c.traverse((o) => {
          if ((o as THREE.Mesh).isMesh) {
            o.castShadow = true;
            o.receiveShadow = true;
          }
        });
        setObj(c);
        onLoaded?.(c);
      },
      (e) => alive && onError?.(e),
    );
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refId]);
  return obj ? <primitive object={obj} /> : null;
}

const SKY_VERT = `varying vec3 vPos; void main(){ vPos = (modelMatrix*vec4(position,1.0)).xyz; gl_Position = projectionMatrix*viewMatrix*modelMatrix*vec4(position,1.0);} `;
const SKY_FRAG = `
uniform vec3 top; uniform vec3 mid; uniform vec3 bottom; varying vec3 vPos;
void main(){ float h = normalize(vPos).y;
  vec3 c = h > 0.0 ? mix(mid, top, pow(h, 0.6)) : mix(mid, bottom, pow(-h, 0.5));
  gl_FragColor = vec4(c, 1.0); }`;

function Puff({ position, scale }: { position: [number, number, number]; scale: number }) {
  const blobs = useMemo(() => {
    const out: { p: [number, number, number]; r: number }[] = [];
    const n = 5;
    for (let i = 0; i < n; i++) {
      const t = i / (n - 1) - 0.5;
      out.push({ p: [t * 2.6, Math.cos(t * 2.4) * 0.5, (i % 2) * 0.4 - 0.2], r: 0.8 + Math.cos(t * 3) * 0.5 });
    }
    return out;
  }, []);
  return (
    <group position={position} scale={scale}>
      {blobs.map((b, i) => (
        <mesh key={i} position={b.p}>
          <icosahedronGeometry args={[b.r, 1]} />
          <meshStandardMaterial color="#fdf6ff" roughness={1} flatShading />
        </mesh>
      ))}
    </group>
  );
}

/** "skyport-clouds": dusk gradient dome, a soft cloud sea below and a few drifting puffs. */
export function SkyEnvironment({ name = "skyport-clouds" }: { name?: string }) {
  const uniforms = useMemo(
    () => ({
      top: { value: new THREE.Color("#2b2f6b") },
      mid: { value: new THREE.Color("#c99be0") },
      bottom: { value: new THREE.Color("#ffd2c2") },
    }),
    [],
  );
  const drift = useRef<THREE.Group>(null);
  useFrame((_, dt) => {
    if (drift.current) drift.current.rotation.y += dt * 0.01;
  });
  const sea = useMemo(() => {
    const rng = mulberry(7);
    return Array.from({ length: 40 }, () => ({
      p: [(rng() - 0.5) * 130, -12 - rng() * 5, (rng() - 0.5) * 130] as [number, number, number],
      s: 1.6 + rng() * 2.2,
    })).filter((c) => Math.hypot(c.p[0], c.p[2]) > 26);
  }, []);
  const puffs = useMemo(() => {
    const rng = mulberry(name.length + 3);
    return Array.from({ length: 7 }, (_, i) => {
      const a = (i / 7) * Math.PI * 2 + rng();
      const r = 48 + rng() * 22;
      return { p: [Math.cos(a) * r, 2 + rng() * 10, Math.sin(a) * r] as [number, number, number], s: 2 + rng() * 2 };
    });
  }, [name]);
  return (
    <>
      <mesh scale={400}>
        <sphereGeometry args={[1, 32, 16]} />
        <shaderMaterial side={THREE.BackSide} vertexShader={SKY_VERT} fragmentShader={SKY_FRAG} uniforms={uniforms} depthWrite={false} />
      </mesh>
      <fog attach="fog" args={["#d9b3e6", 40, 140]} />
      <hemisphereLight args={["#fff1e0", "#7b6fb5", 1.5]} />
      <directionalLight
        position={[12, 18, 8]}
        intensity={2.6}
        color="#fff3e2"
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-18}
        shadow-camera-right={18}
        shadow-camera-top={18}
        shadow-camera-bottom={-18}
        shadow-bias={-0.0006}
        shadow-normalBias={0.04}
      />
      <directionalLight position={[-10, 6, -12]} intensity={0.9} color="#b9a6ff" />
      {sea.map((c, i) => (
        <Puff key={i} position={c.p} scale={c.s} />
      ))}
      <group ref={drift}>
        {puffs.map((c, i) => (
          <Puff key={i} position={c.p} scale={c.s} />
        ))}
      </group>
    </>
  );
}

function mulberry(a: number) {
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Labelled marker for a manifest anchor, drawn in the model's own frame. */
export function AnchorMarker({ name, anchor, size = 1 }: { name: string; anchor: Anchor; size?: number }) {
  const dir = useMemo(() => new THREE.Vector3(...anchor.outward).normalize(), [anchor]);
  const quat = useMemo(() => new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir), [dir]);
  const ring = useRef<THREE.Mesh>(null);
  useFrame(({ clock }) => {
    if (ring.current) {
      const s = 1 + 0.25 * Math.sin(clock.elapsedTime * 3);
      ring.current.scale.setScalar(s);
    }
  });
  const color = anchor.type === "berth" ? "#ffb627" : anchor.type === "boarding-door" ? "#ff5d8f" : "#7ad3ff";
  const label = useMemo(() => labelTexture(name, anchor.type, color), [name, anchor.type, color]);
  return (
    <group position={anchor.position}>
      <mesh renderOrder={10}>
        <sphereGeometry args={[0.09 * size, 20, 12]} />
        <meshBasicMaterial color={color} depthTest={false} transparent />
      </mesh>
      <mesh ref={ring} renderOrder={10}>
        <sphereGeometry args={[0.16 * size, 20, 12]} />
        <meshBasicMaterial color={color} depthTest={false} transparent opacity={0.3} />
      </mesh>
      <group quaternion={quat}>
        <mesh position={[0, 0.35 * size, 0]} renderOrder={10}>
          <cylinderGeometry args={[0.02 * size, 0.02 * size, 0.5 * size, 8]} />
          <meshBasicMaterial color={color} depthTest={false} transparent />
        </mesh>
        <mesh position={[0, 0.66 * size, 0]} renderOrder={10}>
          <coneGeometry args={[0.07 * size, 0.16 * size, 12]} />
          <meshBasicMaterial color={color} depthTest={false} transparent />
        </mesh>
      </group>
      <sprite position={[0, 0.5 * size, 0]} scale={[label.w * 0.0075 * size, label.h * 0.0075 * size, 1]} renderOrder={11}>
        <spriteMaterial map={label.tex} depthTest={false} transparent />
      </sprite>
    </group>
  );
}

/** Frame the camera on an object once it loads. `face` turns the view toward that side (an anchor's outward). */
export function FrameOnLoad({ target, controls, face }: {
  target: THREE.Object3D | null;
  controls: React.RefObject<any>;
  face?: [number, number, number];
}) {
  const { camera } = useThree();
  useEffect(() => {
    if (!target) return;
    const box = new THREE.Box3().setFromObject(target);
    const sphere = box.getBoundingSphere(new THREE.Sphere());
    const cam = camera as THREE.PerspectiveCamera;
    const dist = (sphere.radius / Math.sin(THREE.MathUtils.degToRad(cam.fov) / 2)) * 1.15;
    const dir = new THREE.Vector3(1, 0.62, 1.25);
    if (face) {
      const out = new THREE.Vector3(face[0], 0, face[2]).normalize();
      const side = new THREE.Vector3(-out.z, 0, out.x);
      dir.copy(out).addScaledVector(side, -0.75).add(new THREE.Vector3(0, 0.5, 0));
    }
    cam.position.copy(sphere.center).add(dir.normalize().multiplyScalar(dist));
    cam.near = dist / 100;
    cam.far = dist * 50;
    cam.updateProjectionMatrix();
    controls.current?.target.copy(sphere.center);
    controls.current?.update();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target, camera, controls]);
  return null;
}

export function applyTransform(obj: THREE.Object3D, t: Transform) {
  obj.position.set(...t.position);
  obj.rotation.set(0, THREE.MathUtils.degToRad(t.yaw_deg), 0);
}

/** Pill label drawn to a canvas texture (DOM overlays are avoided so labels stay in the GL frame). */
function labelTexture(name: string, type: string, color: string) {
  const scale = 2;
  const c = document.createElement("canvas");
  const ctx = c.getContext("2d")!;
  const f1 = `700 ${15 * scale}px "Bricolage Grotesque Variable", system-ui, sans-serif`;
  const f2 = `${13 * scale}px "Instrument Sans Variable", system-ui, sans-serif`;
  ctx.font = f1;
  const w1 = ctx.measureText(name).width;
  ctx.font = f2;
  const w2 = ctx.measureText(type).width;
  const pad = 10 * scale;
  c.width = Math.ceil(w1 + w2 + pad * 3);
  c.height = 30 * scale;
  ctx.fillStyle = "#ffffff";
  ctx.strokeStyle = color;
  ctx.lineWidth = 3 * scale;
  ctx.beginPath();
  ctx.roundRect(ctx.lineWidth / 2, ctx.lineWidth / 2, c.width - ctx.lineWidth, c.height - ctx.lineWidth, 12 * scale);
  ctx.fill();
  ctx.stroke();
  ctx.textBaseline = "middle";
  ctx.font = f1;
  ctx.fillStyle = "#2b1d3a";
  ctx.fillText(name, pad, c.height / 2 + scale);
  ctx.font = f2;
  ctx.fillStyle = "#6b5a80";
  ctx.fillText(type, pad * 2 + w1, c.height / 2 + scale);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return { tex, w: c.width / scale, h: c.height / scale };
}
