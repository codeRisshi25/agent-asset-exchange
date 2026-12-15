import { Canvas } from "@react-three/fiber";
import { ContactShadows, OrbitControls } from "@react-three/drei";
import { useRef, useState } from "react";
import * as THREE from "three";
import { Anchor } from "../api";
import { AnchorMarker, FrameOnLoad, Model } from "./parts";

/** Orbit the actual GLB in its own root frame; anchors draw at manifest coordinates. */
export default function ModelViewer({ refId, anchors, showAnchors, onError }: {
  refId: string;
  anchors: Record<string, Anchor>;
  showAnchors: boolean;
  onError?: () => void;
}) {
  const controls = useRef<any>(null);
  const [obj, setObj] = useState<THREE.Object3D | null>(null);
  const size = obj ? new THREE.Box3().setFromObject(obj).getSize(new THREE.Vector3()).length() / 4.5 : 1;
  return (
    <Canvas shadows camera={{ position: [4, 3, 5], fov: 32 }} dpr={[1, 2]}>
      <hemisphereLight args={["#fff4e6", "#8c7fb0", 1.6]} />
      <directionalLight position={[4, 8, 6]} intensity={2.4} castShadow shadow-mapSize={[2048, 2048]} shadow-bias={-0.0006} shadow-normalBias={0.04} shadow-camera-left={-8} shadow-camera-right={8} shadow-camera-top={8} shadow-camera-bottom={-8} />
      <directionalLight position={[-6, 4, -6]} intensity={1} color="#c9b8ff" />
      <Model refId={refId} onLoaded={setObj} onError={onError} />
      {obj && <ContactShadows position={[0, 0.002, 0]} opacity={0.55} scale={size * 14} blur={2.2} far={size * 6} />}
      {obj && (
        <gridHelper args={[size * 18, 18, "#6b6690", "#3a3650"]} position={[0, 0, 0]}>
          <lineBasicMaterial attach="material" color="#5a5578" transparent opacity={0.28} />
        </gridHelper>
      )}
      {showAnchors &&
        Object.entries(anchors).map(([name, a]) => <AnchorMarker key={name} name={name} anchor={a} size={Math.max(0.6, size)} />)}
      <OrbitControls ref={controls} makeDefault enableDamping />
      <FrameOnLoad target={obj} controls={controls} face={Object.values(anchors)[0]?.outward} />
    </Canvas>
  );
}
