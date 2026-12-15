import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { modelUrl, Recipe } from "../api";
import { hasWebGL } from "./webgl";

/**
 * One reusable offscreen renderer captures thumbnails, cached by immutable ref.
 * Every model shares the same light rig and framing so the catalog reads as one collection.
 */

const SIZE = 512;
let renderer: THREE.WebGLRenderer | null = null;
const loader = new GLTFLoader();
const gltfCache = new Map<string, Promise<THREE.Group>>();
const thumbCache = new Map<string, Promise<string>>();
let queue: Promise<unknown> = Promise.resolve();

export function loadModel(ref: string): Promise<THREE.Group> {
  let p = gltfCache.get(ref);
  if (!p) {
    p = loader.loadAsync(modelUrl(ref)).then((g) => g.scene);
    p.catch(() => gltfCache.delete(ref));
    gltfCache.set(ref, p);
  }
  return p;
}

function getRenderer() {
  if (!renderer) {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    renderer.setSize(SIZE, SIZE);
    renderer.setPixelRatio(1);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  }
  return renderer;
}

export function addLightRig(scene: THREE.Scene) {
  scene.add(new THREE.HemisphereLight(0xfff4e6, 0x8c7fb0, 1.6));
  const key = new THREE.DirectionalLight(0xffffff, 2.4);
  key.position.set(4, 8, 6);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.camera.left = key.shadow.camera.bottom = -10;
  key.shadow.camera.right = key.shadow.camera.top = 10;
  key.shadow.bias = -0.0005;
  scene.add(key);
  const rim = new THREE.DirectionalLight(0xc9b8ff, 1.0);
  rim.position.set(-6, 4, -6);
  scene.add(rim);
}

function enableShadows(obj: THREE.Object3D) {
  obj.traverse((o) => {
    if ((o as THREE.Mesh).isMesh) {
      o.castShadow = true;
      o.receiveShadow = true;
    }
  });
}

/** Position a camera so `box` fills the frame from a friendly three-quarter view. */
export function frameBox(camera: THREE.PerspectiveCamera, box: THREE.Box3, dir = new THREE.Vector3(1, 0.62, 1.25)) {
  const sphere = box.getBoundingSphere(new THREE.Sphere());
  const fov = THREE.MathUtils.degToRad(camera.fov);
  const dist = (sphere.radius / Math.sin(fov / 2)) * 1.08;
  camera.position.copy(sphere.center).add(dir.normalize().multiplyScalar(dist));
  camera.near = dist / 100;
  camera.far = dist * 10;
  camera.lookAt(sphere.center);
  camera.updateProjectionMatrix();
  return sphere;
}

function shadowCatcher(box: THREE.Box3) {
  const size = box.getSize(new THREE.Vector3());
  const r = Math.max(size.x, size.z) * 1.4 + 0.5;
  const plane = new THREE.Mesh(new THREE.CircleGeometry(r, 48), new THREE.ShadowMaterial({ opacity: 0.18 }));
  plane.rotation.x = -Math.PI / 2;
  plane.position.y = box.min.y + 0.001;
  plane.receiveShadow = true;
  return plane;
}

function capture(build: () => Promise<{ scene: THREE.Scene; camera: THREE.PerspectiveCamera }>): Promise<string> {
  if (!hasWebGL()) return Promise.reject(new Error("no-webgl"));
  const job = queue.then(async () => {
    const { scene, camera } = await build();
    const r = getRenderer();
    r.setClearColor(0x000000, 0);
    r.render(scene, camera);
    return r.domElement.toDataURL("image/png");
  });
  queue = job.catch(() => undefined);
  return job;
}

export function modelThumbnail(ref: string): Promise<string> {
  let p = thumbCache.get(ref);
  if (!p) {
    p = capture(async () => {
      const model = (await loadModel(ref)).clone(true);
      enableShadows(model);
      const scene = new THREE.Scene();
      addLightRig(scene);
      scene.add(model);
      const box = new THREE.Box3().setFromObject(model);
      scene.add(shadowCatcher(box));
      const camera = new THREE.PerspectiveCamera(30, 1, 0.01, 1000);
      frameBox(camera, box);
      return { scene, camera };
    });
    p.catch(() => thumbCache.delete(ref));
    thumbCache.set(ref, p);
  }
  return p;
}

export function placeInstance(obj: THREE.Object3D, t: { position: number[]; yaw_deg: number }) {
  obj.position.set(t.position[0], t.position[1], t.position[2]);
  obj.rotation.set(0, THREE.MathUtils.degToRad(t.yaw_deg), 0);
}

export function sceneThumbnail(ref: string, recipe: Recipe): Promise<string> {
  let p = thumbCache.get(ref);
  if (!p) {
    p = capture(async () => {
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(0x3a4a86);
      addLightRig(scene);
      for (const inst of recipe.instances) {
        const m = (await loadModel(inst.asset_ref)).clone(true);
        enableShadows(m);
        placeInstance(m, inst.transform);
        scene.add(m);
      }
      const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 1000);
      camera.position.set(...recipe.camera.position);
      camera.lookAt(new THREE.Vector3(...recipe.camera.target));
      return { scene, camera };
    });
    p.catch(() => thumbCache.delete(ref));
    thumbCache.set(ref, p);
  }
  return p;
}
