import React, { useMemo, useRef, useState } from 'react';
import { Canvas, useFrame, ThreeEvent } from '@react-three/fiber';
import { ContactShadows, Html, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import type {
  DistrictMetric,
  GeoFeature,
  LensMode,
  ProjectFeature,
  TwinDataBundle,
} from '../types';
import {
  GANGA_PATH,
  STATUS_COLORS,
  getDistrictColor,
  getDistrictHeight,
  polygonToShapes,
  projectLonLat,
} from '../utils/geo';

interface HoverInfo {
  label: string;
  detail: string;
  x: number;
  y: number;
}

interface BiharSceneProps {
  data: TwinDataBundle;
  lensMode: LensMode;
  year: number;
  showFog: boolean;
  selectedDistrict: string | null;
  selectedProjectId: string | null;
  visibleProjects: ProjectFeature[];
  onSelectDistrict: (name: string) => void;
  onSelectProject: (project: ProjectFeature) => void;
  onHover: (info: HoverInfo | null) => void;
}

function DistrictTile({
  feature,
  metric,
  lensMode,
  selected,
  onSelect,
  onHover,
}: {
  feature: GeoFeature;
  metric: DistrictMetric | undefined;
  lensMode: LensMode;
  selected: boolean;
  onSelect: () => void;
  onHover: (info: HoverInfo | null) => void;
}) {
  const [hovered, setHovered] = useState(false);
  const name = feature.properties.district;

  const targetHeight = getDistrictHeight(metric, lensMode);
  const baseColor = getDistrictColor(metric, lensMode);

  const { geometry, edgeGeometry } = useMemo(() => {
    const shapes =
      feature.geometry.type === 'Polygon'
        ? polygonToShapes(feature.geometry.coordinates as number[][][])
        : (feature.geometry.coordinates as number[][][][]).flatMap((p) => polygonToShapes(p));
    const extrude = new THREE.ExtrudeGeometry(shapes, {
      depth: 1,
      bevelEnabled: true,
      bevelThickness: 0.03,
      bevelSize: 0.02,
      bevelSegments: 2,
      curveSegments: 4,
    });
    extrude.rotateX(-Math.PI / 2);
    const edges = new THREE.EdgesGeometry(extrude, 28);
    return { geometry: extrude, edgeGeometry: edges };
  }, [feature]);

  const groupRef = useRef<THREE.Group>(null);
  const matRef = useRef<THREE.MeshStandardMaterial>(null);

  useFrame((_, rawDelta) => {
    const delta = Math.min(rawDelta, 0.05);
    if (groupRef.current) {
      const nextY = THREE.MathUtils.lerp(
        groupRef.current.scale.y,
        targetHeight + (hovered ? 0.09 : 0) + (selected ? 0.14 : 0),
        delta * 6.5
      );
      groupRef.current.scale.y = nextY;
    }
    if (matRef.current) {
      const desired = new THREE.Color(selected ? '#17544d' : baseColor);
      if (hovered && !selected) desired.offsetHSL(0, 0.05, 0.06);
      matRef.current.color.lerp(desired, delta * 7);
    }
  });

  const handleOver = (e: ThreeEvent<PointerEvent>) => {
    e.stopPropagation();
    setHovered(true);
    document.body.style.cursor = 'pointer';
    const sub = metric
      ? lensMode === 'fog'
        ? `${metric.digitization_pct}% digitized · ${Math.round(metric.fog_density * 100)}% fog`
        : lensMode === 'anomalies'
          ? `${metric.anomaly_count} flagged items · ${metric.doc_count} live docs`
          : lensMode === 'progress'
            ? `${metric.utilization_pct}% avg progress · ${metric.doc_count} live docs`
            : `${metric.doc_count} live docs · ${metric.tender_count} tenders`
      : 'No records yet';
    onHover({ label: name, detail: `${metric?.division ?? 'Bihar'} Division — ${sub}`, x: e.clientX, y: e.clientY });
  };

  const handleMove = (e: ThreeEvent<PointerEvent>) => {
    e.stopPropagation();
    if (!hovered) return;
    const sub = metric
      ? `${metric.doc_count} live docs · ${metric.digitization_pct}% digitized`
      : 'No records yet';
    onHover({ label: name, detail: `${metric?.division ?? 'Bihar'} Division — ${sub}`, x: e.clientX, y: e.clientY });
  };

  const handleOut = () => {
    setHovered(false);
    document.body.style.cursor = 'auto';
    onHover(null);
  };

  const handleClick = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation();
    onSelect();
  };

  return (
    <group ref={groupRef} scale={[1, targetHeight, 1]}>
      <mesh
        geometry={geometry}
        castShadow
        receiveShadow
        onPointerOver={handleOver}
        onPointerMove={handleMove}
        onPointerOut={handleOut}
        onClick={handleClick}
      >
        <meshStandardMaterial
          ref={matRef}
          color={baseColor}
          roughness={0.68}
          metalness={0.05}
        />
      </mesh>
      <lineSegments geometry={edgeGeometry}>
        <lineBasicMaterial color={selected ? '#ffffff' : '#354a45'} transparent opacity={selected ? 0.85 : 0.25} />
      </lineSegments>
    </group>
  );
}

function GangaRiver({ districtMap, lensMode }: { districtMap: Map<string, DistrictMetric>; lensMode: LensMode }) {
  const geom = useMemo(() => {
    const pts = GANGA_PATH.map(([lon, lat]) => {
      const [x, z] = projectLonLat(lon, lat);
      return new THREE.Vector3(x, 0, z);
    });
    const curve = new THREE.CatmullRomCurve3(pts);
    return new THREE.TubeGeometry(curve, 64, 0.085, 6, false);
  }, []);

  const avgY = useMemo(() => {
    const patna = districtMap.get('Patna');
    return getDistrictHeight(patna, lensMode) + 0.025;
  }, [districtMap, lensMode]);

  return (
    <mesh geometry={geom} position={[0, avgY, 0]} scale={[1, 0.22, 1]} receiveShadow>
      <meshStandardMaterial color="#6ea8bd" roughness={0.28} metalness={0.18} transparent opacity={0.82} />
    </mesh>
  );
}

function FogOfWarLayer({
  districts,
  lensMode,
  visible,
}: {
  districts: DistrictMetric[];
  lensMode: LensMode;
  visible: boolean;
}) {
  const groupRef = useRef<THREE.Group>(null);
  const fogDistricts = useMemo(
    () => districts.filter((d) => d.fog_density >= 0.45),
    [districts]
  );

  useFrame(({ clock }) => {
    if (!groupRef.current) return;
    const t = clock.getElapsedTime();
    groupRef.current.children.forEach((child, idx) => {
      child.position.y += Math.sin(t * 0.65 + idx * 1.1) * 0.0008;
      child.rotation.y = Math.sin(t * 0.22 + idx * 0.7) * 0.12;
    });
  });

  if (!visible) return null;

  return (
    <group ref={groupRef}>
      {fogDistricts.map((d) => {
        const [x, z] = projectLonLat(d.centroid[0], d.centroid[1]);
        const baseH = getDistrictHeight(d, lensMode) + 0.52;
        const s = 0.26 + d.fog_density * 0.42;
        const opacity = 0.22 + d.fog_density * 0.34;
        return (
          <group key={d.district} position={[x, baseH, z]}>
            <mesh position={[0, 0, 0]} scale={[s * 1.35, s * 0.48, s]}>
              <dodecahedronGeometry args={[1, 0]} />
              <meshStandardMaterial color="#f4f6f4" transparent opacity={opacity} depthWrite={false} roughness={0.95} />
            </mesh>
            <mesh position={[s * 0.68, -0.05, s * 0.25]} scale={[s * 0.78, s * 0.36, s * 0.72]}>
              <dodecahedronGeometry args={[1, 0]} />
              <meshStandardMaterial color="#eef2ef" transparent opacity={opacity * 0.9} depthWrite={false} roughness={0.95} />
            </mesh>
            <mesh position={[-s * 0.62, -0.04, -s * 0.2]} scale={[s * 0.85, s * 0.38, s * 0.7]}>
              <dodecahedronGeometry args={[1, 0]} />
              <meshStandardMaterial color="#eef2ef" transparent opacity={opacity * 0.85} depthWrite={false} roughness={0.95} />
            </mesh>
          </group>
        );
      })}
    </group>
  );
}

function ProjectPinsInstanced({
  projects,
  districtMap,
  lensMode,
  selectedProjectId,
  onSelectProject,
  onHover,
}: {
  projects: ProjectFeature[];
  districtMap: Map<string, DistrictMetric>;
  lensMode: LensMode;
  selectedProjectId: string | null;
  onSelectProject: (p: ProjectFeature) => void;
  onHover: (info: HoverInfo | null) => void;
}) {
  // Partition pins by visual archetype so we render smoothly using InstancedMesh
  const buckets = useMemo(() => {
    const completed: ProjectFeature[] = [];
    const active: ProjectFeature[] = [];
    const delayed: ProjectFeature[] = [];
    const stalled: ProjectFeature[] = [];
    for (const p of projects) {
      const st = p.properties.status;
      if (st === 'completed') completed.push(p);
      else if (st === 'delayed') delayed.push(p);
      else if (st === 'stalled') stalled.push(p);
      else active.push(p);
    }
    return { completed, active, delayed, stalled };
  }, [projects]);

  return (
    <group>
      <InstancedPinGroup
        items={buckets.completed}
        districtMap={districtMap}
        lensMode={lensMode}
        color={STATUS_COLORS.completed}
        shape="tower"
        selectedProjectId={selectedProjectId}
        onSelectProject={onSelectProject}
        onHover={onHover}
      />
      <InstancedPinGroup
        items={buckets.active}
        districtMap={districtMap}
        lensMode={lensMode}
        color={STATUS_COLORS.in_progress}
        shape="pin"
        selectedProjectId={selectedProjectId}
        onSelectProject={onSelectProject}
        onHover={onHover}
      />
      <InstancedPinGroup
        items={buckets.delayed}
        districtMap={districtMap}
        lensMode={lensMode}
        color={STATUS_COLORS.delayed}
        shape="scaffold"
        pulse
        selectedProjectId={selectedProjectId}
        onSelectProject={onSelectProject}
        onHover={onHover}
      />
      <InstancedPinGroup
        items={buckets.stalled}
        districtMap={districtMap}
        lensMode={lensMode}
        color={STATUS_COLORS.stalled}
        shape="wire"
        pulse
        selectedProjectId={selectedProjectId}
        onSelectProject={onSelectProject}
        onHover={onHover}
      />
    </group>
  );
}

function InstancedPinGroup({
  items,
  districtMap,
  lensMode,
  color,
  shape,
  pulse = false,
  selectedProjectId,
  onSelectProject,
  onHover,
}: {
  items: ProjectFeature[];
  districtMap: Map<string, DistrictMetric>;
  lensMode: LensMode;
  color: string;
  shape: 'tower' | 'pin' | 'scaffold' | 'wire';
  pulse?: boolean;
  selectedProjectId: string | null;
  onSelectProject: (p: ProjectFeature) => void;
  onHover: (info: HoverInfo | null) => void;
}) {
  const meshRef = useRef<THREE.InstancedMesh>(null);
  const dummy = useMemo(() => new THREE.Object3D(), []);

  const placements = useMemo(() => {
    return items.map((item) => {
      const [x, z] = projectLonLat(item.geometry.coordinates[0], item.geometry.coordinates[1]);
      const d = districtMap.get(item.properties.district);
      const baseY = getDistrictHeight(d, lensMode) + 0.04;
      const isDemo = item.properties.source_kind === 'sample_demo';
      const isSelected = item.properties.id === selectedProjectId;
      const scale = isSelected ? 1.85 : isDemo ? 1.32 : 0.72;
      const heightScale = isDemo
        ? Math.min(2.2, 0.9 + ((item.properties.budget_crore ?? 120) / 1400))
        : 0.85;
      return { x, y: baseY, z, scale, heightScale };
    });
  }, [items, districtMap, lensMode, selectedProjectId]);

  useFrame(({ clock }) => {
    const mesh = meshRef.current;
    if (!mesh) return;
    const t = clock.getElapsedTime();
    for (let i = 0; i < placements.length; i++) {
      const pl = placements[i];
      const wobble = pulse ? 1 + Math.sin(t * 3.2 + i * 0.7) * 0.12 : 1;
      const sy = pl.scale * pl.heightScale * wobble;
      dummy.position.set(pl.x, pl.y + sy * 0.14, pl.z);
      dummy.rotation.set(0, shape === 'wire' ? t * 0.6 + i : 0, 0);
      dummy.scale.set(pl.scale * wobble, sy, pl.scale * wobble);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
    }
    mesh.instanceMatrix.needsUpdate = true;
  });

  if (items.length === 0) return null;

  return (
    <instancedMesh
      key={`${shape}-${items.length}`}
      ref={meshRef}
      args={[undefined, undefined, items.length]}
      castShadow={shape !== 'wire'}
      onClick={(e) => {
        e.stopPropagation();
        if (e.instanceId !== undefined && items[e.instanceId]) {
          onSelectProject(items[e.instanceId]);
        }
      }}
      onPointerOver={(e) => {
        e.stopPropagation();
        if (e.instanceId !== undefined && items[e.instanceId]) {
          document.body.style.cursor = 'pointer';
          const p = items[e.instanceId].properties;
          onHover({
            label: p.title.slice(0, 72),
            detail: `${p.district} · ${p.status.replace('_', ' ')} · ${p.source_kind === 'sample_demo' ? 'DEMO' : 'LIVE'}`,
            x: e.clientX,
            y: e.clientY,
          });
        }
      }}
      onPointerOut={() => {
        document.body.style.cursor = 'auto';
        onHover(null);
      }}
    >
      {shape === 'tower' && <boxGeometry args={[0.11, 0.28, 0.11]} />}
      {shape === 'pin' && <cylinderGeometry args={[0.04, 0.065, 0.22, 6]} />}
      {shape === 'scaffold' && <boxGeometry args={[0.12, 0.26, 0.12]} />}
      {shape === 'wire' && <octahedronGeometry args={[0.12, 0]} />}
      <meshStandardMaterial
        color={color}
        wireframe={shape === 'wire'}
        roughness={0.45}
        metalness={0.1}
        emissive={pulse ? color : '#000000'}
        emissiveIntensity={pulse ? 0.25 : 0}
      />
    </instancedMesh>
  );
}

function DistrictLabels({
  districts,
  lensMode,
}: {
  districts: DistrictMetric[];
  lensMode: LensMode;
}) {
  // Show crisp labels for major division HQs & top activity districts so map stays legible
  const featured = useMemo(
    () =>
      new Set([
        'Patna',
        'Gaya',
        'Muzaffarpur',
        'Bhagalpur',
        'Darbhanga',
        'Purnia',
        'Munger',
        'Saran',
        'Saharsa',
        'West Champaran',
        'Rohtas',
        'Begusarai',
      ]),
    []
  );

  return (
    <group>
      {districts
        .filter((d) => featured.has(d.district))
        .map((d) => {
          const [x, z] = projectLonLat(d.centroid[0], d.centroid[1]);
          const y = getDistrictHeight(d, lensMode) + 0.12;
          return (
            <Html
              key={d.district}
              position={[x, y, z]}
              center
              distanceFactor={14}
              zIndexRange={[1, 10]}
              style={{ pointerEvents: 'none' }}
            >
              <span
                style={{
                  fontFamily: 'Space Grotesk, sans-serif',
                  fontSize: '10px',
                  fontWeight: 600,
                  color: '#1b2826',
                  background: 'rgba(252,253,250,0.78)',
                  padding: '1px 5px',
                  borderRadius: '4px',
                  whiteSpace: 'nowrap',
                  border: '1px solid rgba(27,40,38,0.12)',
                }}
              >
                {d.district}
              </span>
            </Html>
          );
        })}
    </group>
  );
}

export function BiharScene({
  data,
  lensMode,
  showFog,
  selectedDistrict,
  selectedProjectId,
  visibleProjects,
  onSelectDistrict,
  onSelectProject,
  onHover,
}: BiharSceneProps) {
  const districtMap = useMemo(() => {
    const m = new Map<string, DistrictMetric>();
    for (const d of data.districts) m.set(d.district, d);
    return m;
  }, [data.districts]);

  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      camera={{ position: [0.5, 9.8, 10.6], fov: 40, near: 0.1, far: 100 }}
      gl={{ antialias: true, powerPreference: 'high-performance' }}
      onPointerMissed={() => onHover(null)}
    >
      <color attach="background" args={['#e8ede7']} />
      <fog attach="fog" args={['#e8ede7', 22, 42]} />

      {/* Warm daylight architectural scale-model lighting */}
      <ambientLight intensity={0.78} color="#f8fbf6" />
      <hemisphereLight args={['#f4f7f2', '#bcc7bc', 0.65]} />
      <directionalLight
        position={[9, 16, 10]}
        intensity={1.35}
        color="#fff8ea"
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-10}
        shadow-camera-right={10}
        shadow-camera-top={8}
        shadow-camera-bottom={-8}
        shadow-bias={-0.0005}
      />
      <directionalLight position={[-10, 8, -8]} intensity={0.45} color="#cfe0dc" />

      {/* Tactile drafting board plinth */}
      <mesh position={[0, -0.08, 0]} receiveShadow>
        <boxGeometry args={[17.5, 0.16, 12.2]} />
        <meshStandardMaterial color="#f5f6f2" roughness={0.9} metalness={0.02} />
      </mesh>
      <ContactShadows position={[0, 0.01, 0]} opacity={0.28} scale={18} blur={2.4} far={4} />

      {/* 38 Extruded Bihar Districts */}
      <group>
        {data.geo.features.map((feat) => {
          const name = feat.properties.district;
          return (
            <DistrictTile
              key={name}
              feature={feat}
              metric={districtMap.get(name)}
              lensMode={lensMode}
              selected={selectedDistrict === name}
              onSelect={() => onSelectDistrict(name)}
              onHover={onHover}
            />
          );
        })}
      </group>

      <GangaRiver districtMap={districtMap} lensMode={lensMode} />

      <ProjectPinsInstanced
        projects={visibleProjects}
        districtMap={districtMap}
        lensMode={lensMode}
        selectedProjectId={selectedProjectId}
        onSelectProject={onSelectProject}
        onHover={onHover}
      />

      <FogOfWarLayer districts={data.districts} lensMode={lensMode} visible={showFog} />
      <DistrictLabels districts={data.districts} lensMode={lensMode} />

      <OrbitControls
        makeDefault
        enableDamping
        dampingFactor={0.06}
        minDistance={3.2}
        maxDistance={24}
        maxPolarAngle={Math.PI / 2.15}
        target={[0, 0.2, 0.45]}
      />
    </Canvas>
  );
}
