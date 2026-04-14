import { useRef, useMemo, useEffect, useState } from 'react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { Billboard, Html, OrbitControls } from '@react-three/drei'
import * as THREE from 'three'
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib'
import {
  INTERIOR_DOORS,
  MODULE_ROLE_LABEL,
  MOUNT_SURFACE_LABEL,
  ROOM_SCENE,
  moduleToScenePosition,
  type ModulePlacement,
  type RoomKey,
} from '../constants/spatialLayout'
import { useDashboardStore, type SensorNode } from '../stores/dashboardStore'

// ===== Constants =====
const APT = { totalW: 12, totalD: 7, wallH: 2.8 }
const ROOMS = ROOM_SCENE
const ENTRANCE = { x: -APT.totalW / 2, z: 1.5, width: 1.0, height: 2.2 }

const ROOM_VIEWS: Record<string, { pos: [number,number,number]; target: [number,number,number] }> = {
  all: { pos: [0, 12, 11], target: [0, 0, 0] },
  A: { pos: [-3.5, 8, 6], target: [-3.2, 0, -0.5] },
  B: { pos: [3, 8, 3], target: [2.8, 0, -2.1] },
  C: { pos: [3, 8, 7], target: [2.8, 0, 1.5] },
}

type DrillViewKey = 'all' | keyof typeof ROOMS

function createCanvasTexture(width: number, height: number, draw: (ctx: CanvasRenderingContext2D) => void) {
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')

  if (!ctx) {
    throw new Error('Canvas 2D context is unavailable')
  }

  canvas.width = width
  canvas.height = height
  ctx.clearRect(0, 0, width, height)
  draw(ctx)

  const texture = new THREE.CanvasTexture(canvas)
  texture.minFilter = THREE.LinearFilter
  return texture
}

// ===== Camera Controller =====
function CameraController({ target }: { target: string }) {
  const { camera } = useThree()
  const controlsRef = useRef<OrbitControlsImpl | null>(null)
  const progressRef = useRef(0)
  const startPosRef = useRef(new THREE.Vector3())
  const startTargetRef = useRef(new THREE.Vector3())
  const prevTarget = useRef(target)

  useEffect(() => {
    if (prevTarget.current !== target) {
      startPosRef.current.copy(camera.position)
      if (controlsRef.current) startTargetRef.current.copy(controlsRef.current.target)
      progressRef.current = 0
      prevTarget.current = target
    }
  }, [target, camera])

  useFrame((_, delta) => {
    if (progressRef.current >= 1) return
    progressRef.current = Math.min(progressRef.current + delta * 1.8, 1)
    const ease = 1 - Math.pow(1 - progressRef.current, 3)
    const view = ROOM_VIEWS[target] || ROOM_VIEWS.all
    const endPos = new THREE.Vector3(...view.pos)
    const endTarget = new THREE.Vector3(...view.target)
    camera.position.lerpVectors(startPosRef.current, endPos, ease)
    if (controlsRef.current) {
      controlsRef.current.target.lerpVectors(startTargetRef.current, endTarget, ease)
    }
  })

  return <OrbitControls ref={controlsRef} enableDamping dampingFactor={0.08} maxPolarAngle={Math.PI / 2.2} />
}

// ===== Apartment Walls =====
function ApartmentWalls() {
  const h = APT.wallH
  const dividerX = ROOMS.A.x + ROOMS.A.w / 2
  const dividerZ = (ROOMS.B.z + ROOMS.B.d / 2 + ROOMS.C.z - ROOMS.C.d / 2) / 2
  const wallMat = useMemo(() => new THREE.LineBasicMaterial({ color: 0x00b4dc, transparent: true, opacity: 0.35 }), [])
  const panelMat = useMemo(() => new THREE.MeshBasicMaterial({ color: 0x00b4dc, transparent: true, opacity: 0.03, side: THREE.DoubleSide }), [])
  const shellGeometry = useMemo(() => new THREE.BoxGeometry(APT.totalW, h, APT.totalD), [h])
  const edgesGeometry = useMemo(() => new THREE.EdgesGeometry(shellGeometry), [shellGeometry])

  useEffect(() => {
    return () => {
      wallMat.dispose()
      panelMat.dispose()
      edgesGeometry.dispose()
      shellGeometry.dispose()
    }
  }, [edgesGeometry, panelMat, shellGeometry, wallMat])

  return (
    <group>
      {/* Outer walls */}
      <lineSegments geometry={edgesGeometry} material={wallMat} />
      <mesh position={[0, h / 2, 0]} material={panelMat}>
        <boxGeometry args={[APT.totalW, h, APT.totalD]} />
      </mesh>

      {/* Floor */}
      <mesh rotation-x={-Math.PI / 2} position-y={-0.01}>
        <planeGeometry args={[APT.totalW, APT.totalD]} />
        <meshBasicMaterial color={0x0a1628} transparent opacity={0.8} />
      </mesh>
      <gridHelper args={[Math.max(APT.totalW, APT.totalD) * 1.5, 30, 0x0a2a4a, 0x071422]} position-y={-0.02} />

      {/* Divider A|BC */}
      <mesh position={[dividerX, h / 2, 0]}>
        <boxGeometry args={[0.08, h, APT.totalD]} />
        <meshBasicMaterial color={0x00b4dc} transparent opacity={0.12} />
      </mesh>

      {/* Divider B|C */}
      <mesh position={[ROOMS.B.x, h / 2, dividerZ]}>
        <boxGeometry args={[ROOMS.B.w, h, 0.08]} />
        <meshBasicMaterial color={0x00b4dc} transparent opacity={0.12} />
      </mesh>
    </group>
  )
}

function EntranceMarker() {
  const texture = useMemo(() => {
    return createCanvasTexture(320, 84, (ctx) => {
      ctx.textAlign = 'center'
      ctx.fillStyle = '#00d4ff'
      ctx.font = '600 28px Inter, sans-serif'
      ctx.fillText('🚪 입구', 160, 28)
      ctx.fillStyle = 'rgba(0,212,255,0.7)'
      ctx.font = '16px "JetBrains Mono", monospace'
      ctx.fillText('ENTRY', 160, 54)
      ctx.fillStyle = 'rgba(148,163,184,0.85)'
      ctx.font = '14px Inter, sans-serif'
      ctx.fillText('현관 진입 포인트', 160, 74)
    })
  }, [])

  useEffect(() => {
    return () => {
      texture.dispose()
    }
  }, [texture])

  return (
    <group position={[ENTRANCE.x, 0, ENTRANCE.z]} renderOrder={850}>
      <mesh position={[0, ENTRANCE.height / 2, 0]} renderOrder={850}>
        <boxGeometry args={[0.06, ENTRANCE.height, ENTRANCE.width]} />
        <meshBasicMaterial color={0x00d4ff} transparent opacity={0.28} depthTest={false} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position={[0, 0.02, 0]} renderOrder={851}>
        <ringGeometry args={[0.45, 0.8, 24]} />
        <meshBasicMaterial color={0x00d4ff} transparent opacity={0.2} depthTest={false} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      <mesh position={[0.55, 0.12, 0]} rotation-z={Math.PI / 2} rotation-y={Math.PI / 2} renderOrder={852}>
        <coneGeometry args={[0.2, 0.5, 4]} />
        <meshBasicMaterial color={0x00d4ff} transparent opacity={0.55} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh position={[1.45, 0.05, 0]} renderOrder={849}>
        <boxGeometry args={[1.9, 0.03, 0.04]} />
        <meshBasicMaterial color={0x00d4ff} transparent opacity={0.28} depthTest={false} depthWrite={false} />
      </mesh>
      <Billboard position={[-0.75, 1.35, 0]} follow>
        <sprite scale={[2.8, 0.74, 1]} renderOrder={853}>
          <spriteMaterial map={texture} transparent depthTest={false} depthWrite={false} />
        </sprite>
      </Billboard>
    </group>
  )
}

function heatColor(intensity: number) {
  if (intensity < 0.5) {
    const ratio = intensity / 0.5
    return new THREE.Color(0.08 + ratio * 0.9, 0.12 + ratio * 0.35, 0.25 * (1 - ratio))
  }

  const ratio = (intensity - 0.5) / 0.5
  return new THREE.Color(0.98, 0.47 * (1 - ratio) + 0.12 * ratio, 0.08)
}

function InteriorDoors() {
  return (
    <group>
      {INTERIOR_DOORS.map((door) => {
        return (
          <group key={door.id} renderOrder={640}>
            <mesh position={[door.x, door.height / 2, door.z]} renderOrder={640}>
              <boxGeometry args={door.axis === 'yz' ? [0.04, door.height, door.width] : [door.width, door.height, 0.04]} />
              <meshBasicMaterial color={0x00d4ff} transparent opacity={0.18} depthTest={false} depthWrite={false} />
            </mesh>
            <mesh
              position={door.axis === 'yz' ? [door.x + 0.25 * door.swing, door.height / 2, door.z] : [door.x, door.height / 2, door.z + 0.25 * door.swing]}
              rotation-y={door.axis === 'yz' ? Math.PI / 2 + 0.35 * door.swing : 0.35 * door.swing}
              renderOrder={641}
            >
              <planeGeometry args={[door.width, door.height]} />
              <meshBasicMaterial color={0x00d4ff} transparent opacity={0.08} depthTest={false} depthWrite={false} side={THREE.DoubleSide} />
            </mesh>
          </group>
        )
      })}
    </group>
  )
}

function moduleRoleColor(role: ModulePlacement['role']) {
  if (role === 'corner') return '#00d4ff'
  if (role === 'thru') return '#f59e0b'
  if (role === 'ext') return '#93c5fd'
  return '#a78bfa'
}

function mountSurfaceConfig(surface: SensorNode['mountSurface'], sensorHeight: number) {
  const ceilingOffset = Math.max(APT.wallH - sensorHeight - 0.04, 0.08)

  switch (surface) {
    case 'northWall':
      return { platePosition: [0, 0, -0.1] as const, plateRotation: [0, 0, 0] as const, connectorPosition: [0, 0, -0.05] as const, connectorRotation: [Math.PI / 2, 0, 0] as const, connectorLength: 0.1, indicatorPosition: [0, 0, 0.09] as const }
    case 'southWall':
      return { platePosition: [0, 0, 0.1] as const, plateRotation: [0, 0, 0] as const, connectorPosition: [0, 0, 0.05] as const, connectorRotation: [Math.PI / 2, 0, 0] as const, connectorLength: 0.1, indicatorPosition: [0, 0, -0.09] as const }
    case 'eastWall':
      return { platePosition: [0.1, 0, 0] as const, plateRotation: [0, Math.PI / 2, 0] as const, connectorPosition: [0.05, 0, 0] as const, connectorRotation: [0, 0, Math.PI / 2] as const, connectorLength: 0.1, indicatorPosition: [-0.09, 0, 0] as const }
    case 'westWall':
    case 'entranceFrame':
      return { platePosition: [-0.1, 0, 0] as const, plateRotation: [0, Math.PI / 2, 0] as const, connectorPosition: [-0.05, 0, 0] as const, connectorRotation: [0, 0, Math.PI / 2] as const, connectorLength: 0.1, indicatorPosition: [0.09, 0, 0] as const }
    case 'ceilingDrop':
      return { platePosition: [0, ceilingOffset, 0] as const, plateRotation: [-Math.PI / 2, 0, 0] as const, connectorPosition: [0, ceilingOffset / 2, 0] as const, connectorRotation: [0, 0, 0] as const, connectorLength: ceilingOffset, indicatorPosition: [0, -0.07, 0] as const }
    case 'ceiling':
    default:
      return { platePosition: [0, ceilingOffset, 0] as const, plateRotation: [-Math.PI / 2, 0, 0] as const, connectorPosition: [0, ceilingOffset / 2, 0] as const, connectorRotation: [0, 0, 0] as const, connectorLength: ceilingOffset, indicatorPosition: [0, -0.07, 0] as const }
  }
}

function ModuleNodeMarker({ sensor }: { sensor: SensorNode }) {
  const [hovered, setHovered] = useState(false)
  const position = moduleToScenePosition(sensor)
  const isAlive = sensor.status !== 'dead'
  const color = isAlive ? '#10b981' : '#ef4444'
  const roleColor = moduleRoleColor(sensor.role)
  const mount = mountSurfaceConfig(sensor.mountSurface, position.y)

  return (
    <group position={[position.x, position.y, position.z]} renderOrder={560}>
      <mesh position={mount.platePosition} rotation={mount.plateRotation} renderOrder={557}>
        <planeGeometry args={[0.18, 0.12]} />
        <meshBasicMaterial color={sensor.mountSurface === 'entranceFrame' ? 0x38bdf8 : 0x5b7c9d} transparent opacity={0.28} depthTest={false} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      <mesh position={mount.connectorPosition} rotation={mount.connectorRotation} renderOrder={558}>
        <cylinderGeometry args={[0.012, 0.012, Math.max(mount.connectorLength, 0.06), 8]} />
        <meshBasicMaterial color={0x5b7c9d} transparent opacity={0.36} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh
        renderOrder={560}
        onPointerOver={(event) => {
          event.stopPropagation()
          setHovered(true)
          document.body.style.cursor = 'pointer'
        }}
        onPointerOut={(event) => {
          event.stopPropagation()
          setHovered(false)
          document.body.style.cursor = 'default'
        }}
      >
        <boxGeometry args={[sensor.role === 'thru' ? 0.2 : 0.18, 0.08, 0.12]} />
        <meshBasicMaterial color={0xe2e8f0} transparent opacity={0.94} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh position={mount.indicatorPosition} renderOrder={561}>
        <sphereGeometry args={[sensor.role === 'thru' ? 0.05 : 0.045, 14, 12]} />
        <meshBasicMaterial color={color} transparent opacity={0.98} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh position={[0, -0.01, 0]} renderOrder={559}>
        <ringGeometry args={[0.08, sensor.role === 'thru' ? 0.18 : 0.15, 18]} />
        <meshBasicMaterial color={roleColor} transparent opacity={0.18} depthTest={false} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      {hovered && (
        <Html position={[0, 0.36, 0]} center distanceFactor={10} style={{ pointerEvents: 'none' }}>
          <div className="module-tooltip">
            <div className="module-tooltip-title">{sensor.name}</div>
            <div className="module-tooltip-meta">{isAlive ? 'alive' : 'dead'} · {MODULE_ROLE_LABEL[sensor.role]} · {MOUNT_SURFACE_LABEL[sensor.mountSurface]}</div>
            <div className="module-tooltip-copy">{sensor.description}</div>
            <div className="module-tooltip-copy">RSSI {sensor.telemetry.rssiDbm} dBm · 배터리 {sensor.telemetry.batteryPct ?? '--'}% · packet {sensor.telemetry.packetHealth.toFixed(2)}</div>
          </div>
        </Html>
      )}
    </group>
  )
}

function ModuleNodes({ currentView, sensorNodes }: { currentView: DrillViewKey; sensorNodes: SensorNode[] }) {
  const visibleModules = useMemo(() => {
    return sensorNodes.filter((sensor) => currentView === 'all' || sensor.room === currentView)
  }, [currentView, sensorNodes])

  return (
    <group>
      {visibleModules.map((sensor) => {
        return <ModuleNodeMarker key={sensor.id} sensor={sensor} />
      })}
    </group>
  )
}

function RoomSizeLabels({ currentView }: { currentView: DrillViewKey }) {
  const textures = useMemo(() => {
    return (Object.entries(ROOMS) as Array<[RoomKey, typeof ROOMS.A]>).map(([roomKey, room]) => {
      const texture = createCanvasTexture(320, 76, (ctx) => {
        ctx.textAlign = 'center'
        ctx.fillStyle = 'rgba(0,212,255,0.9)'
        ctx.font = '600 24px Inter, sans-serif'
        ctx.fillText(`${room.name} (${roomKey})`, 160, 26)
        ctx.fillStyle = 'rgba(226,232,240,0.92)'
        ctx.font = '18px "JetBrains Mono", monospace'
        ctx.fillText(room.sizeLabel, 160, 50)
        ctx.fillStyle = 'rgba(148,163,184,0.85)'
        ctx.font = '14px Inter, sans-serif'
        ctx.fillText(room.areaLabel, 160, 70)
      })

      return { roomKey, room, texture }
    })
  }, [])

  useEffect(() => {
    return () => {
      textures.forEach(({ texture }) => texture.dispose())
    }
  }, [textures])

  return (
    <group>
      {textures
        .filter(({ roomKey }) => currentView === 'all' || roomKey === currentView)
        .map(({ roomKey, room, texture }) => (
          <Billboard key={roomKey} position={[room.x, 0.35, room.z]} follow>
            <sprite scale={[2.8, 0.72, 1]} renderOrder={520}>
              <spriteMaterial map={texture} transparent depthTest={false} depthWrite={false} />
            </sprite>
          </Billboard>
        ))}
    </group>
  )
}

function HeatmapField({ currentView, occupants, roomVerdicts }: {
  currentView: DrillViewKey
  occupants: Array<{ x: number; z: number; likelihood: number; room: string }>
  roomVerdicts: Array<{ id: string; verdict: string }>
}) {
  const hotspots = useMemo(() => {
    const result: Array<{ id: string; x: number; z: number; intensity: number; radius: number }> = []

    roomVerdicts.forEach((roomState) => {
      const room = ROOMS[roomState.id as RoomKey]

      if (roomState.verdict === 'clear') {
        result.push({ id: `${roomState.id}-ambient`, x: room.x, z: room.z, intensity: 0.08, radius: 0.55 })
      }

      if (roomState.verdict === 'unknown') {
        result.push({ id: `${roomState.id}-uncertain-left`, x: room.x - room.w * 0.24, z: room.z + room.d * 0.02, intensity: 0.18, radius: 0.72 })
        result.push({ id: `${roomState.id}-uncertain-right`, x: room.x + room.w * 0.1, z: room.z + room.d * 0.22, intensity: 0.14, radius: 0.64 })
      }
    })

    occupants.forEach((occupant, index) => {
      result.push({
        id: `occupant-${index}`,
        x: occupant.x,
        z: occupant.z,
        intensity: occupant.likelihood,
        radius: occupant.likelihood >= 0.85 ? 1.05 : 0.88,
      })
    })

    result.push({ id: 'entrance-flow', x: ENTRANCE.x + 1.3, z: ENTRANCE.z + 0.15, intensity: 0.4, radius: 0.76 })

    return result.filter((spot) => {
      if (currentView === 'all') return true
      const room = ROOMS[currentView]
      return Math.abs(spot.x - room.x) <= room.w / 2 + 0.8 && Math.abs(spot.z - room.z) <= room.d / 2 + 0.8
    })
  }, [currentView, occupants, roomVerdicts])

  return (
    <group>
      {hotspots.map((spot) => {
        const color = heatColor(spot.intensity)
        const height = 0.16 + spot.intensity * 1.3

        return (
          <group key={spot.id} position={[spot.x, 0, spot.z]} renderOrder={720}>
            <mesh rotation-x={-Math.PI / 2} position={[0, 0.02, 0]} renderOrder={720}>
              <circleGeometry args={[spot.radius, 28]} />
              <meshBasicMaterial color={color} transparent opacity={0.16 + spot.intensity * 0.16} depthTest={false} depthWrite={false} side={THREE.DoubleSide} />
            </mesh>
            <mesh rotation-x={-Math.PI / 2} position={[0, 0.03, 0]} renderOrder={721}>
              <ringGeometry args={[spot.radius * 0.55, spot.radius * 0.9, 24]} />
              <meshBasicMaterial color={color} transparent opacity={0.22} depthTest={false} depthWrite={false} side={THREE.DoubleSide} />
            </mesh>
            <mesh position={[0, height / 2, 0]} renderOrder={722}>
              <cylinderGeometry args={[spot.radius * 0.42, spot.radius * 0.58, height, 18]} />
              <meshBasicMaterial color={color} transparent opacity={0.22 + spot.intensity * 0.08} depthTest={false} depthWrite={false} />
            </mesh>
            <Billboard position={[0, height + 0.22, 0]} follow>
              <mesh renderOrder={723}>
                <circleGeometry args={[0.12 + spot.intensity * 0.14, 20]} />
                <meshBasicMaterial color={color} transparent opacity={0.78} depthTest={false} depthWrite={false} />
              </mesh>
            </Billboard>
          </group>
        )
      })}
    </group>
  )
}

// ===== Human Figure =====
function HumanFigure({ occupant }: { occupant: { x: number; z: number; likelihood: number; label: string; status: string } }) {
  const groupRef = useRef<THREE.Group>(null)

  const texture = useMemo(() => {
    return createCanvasTexture(400, 96, (ctx) => {
      ctx.textAlign = 'center'
      ctx.fillStyle = '#ff4444'
      ctx.font = 'bold 26px Inter, sans-serif'
      ctx.fillText(`⚠ ${occupant.label}`, 200, 28)
      ctx.fillStyle = 'rgba(255,120,120,0.8)'
      ctx.font = '18px monospace'
      ctx.fillText(`likelihood ${occupant.likelihood.toFixed(2)}`, 200, 52)
      ctx.fillStyle = 'rgba(255,200,100,0.7)'
      ctx.font = '14px Inter, sans-serif'
      ctx.fillText(occupant.status, 200, 74)
    })
  }, [occupant.label, occupant.likelihood, occupant.status])

  useEffect(() => {
    return () => {
      texture.dispose()
    }
  }, [texture])

  useFrame(({ clock }) => {
    if (!groupRef.current) return
    const t = clock.elapsedTime
    // Lerp position
    groupRef.current.position.x += (occupant.x - groupRef.current.position.x) * 0.03
    groupRef.current.position.z += (occupant.z - groupRef.current.position.z) * 0.03
    groupRef.current.position.y = Math.sin(t * 0.8) * 0.04
  })

  return (
    <group ref={groupRef} position={[occupant.x, 0, occupant.z]} renderOrder={999}>
      <mesh position={[0, 1.05, 0]} renderOrder={998}>
        <cylinderGeometry args={[0.04, 0.04, 2.2, 10]} />
        <meshBasicMaterial color={0xff4444} transparent opacity={0.24} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh position-y={1.35} renderOrder={999}>
        <sphereGeometry args={[0.18, 16, 12]} />
        <meshBasicMaterial color={0xff3333} transparent opacity={0.9} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh position-y={0.78} renderOrder={999}>
        <cylinderGeometry args={[0.2, 0.24, 0.85, 12]} />
        <meshBasicMaterial color={0xff3333} transparent opacity={0.9} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh position={[-0.32, 0.75, 0]} rotation-z={0.2} renderOrder={999}>
        <cylinderGeometry args={[0.07, 0.07, 0.6, 8]} />
        <meshBasicMaterial color={0xff5555} transparent opacity={0.75} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh position={[0.32, 0.75, 0]} rotation-z={-0.2} renderOrder={999}>
        <cylinderGeometry args={[0.07, 0.07, 0.6, 8]} />
        <meshBasicMaterial color={0xff5555} transparent opacity={0.75} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh position={[-0.12, 0.33, 0]} renderOrder={999}>
        <cylinderGeometry args={[0.09, 0.08, 0.65, 8]} />
        <meshBasicMaterial color={0xff5555} transparent opacity={0.75} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh position={[0.12, 0.33, 0]} renderOrder={999}>
        <cylinderGeometry args={[0.09, 0.08, 0.65, 8]} />
        <meshBasicMaterial color={0xff5555} transparent opacity={0.75} depthTest={false} depthWrite={false} />
      </mesh>
      <mesh rotation-x={-Math.PI / 2} position-y={0.03} renderOrder={999}>
        <ringGeometry args={[0.3, 0.8, 24]} />
        <meshBasicMaterial color={0xff2222} transparent opacity={0.35} depthTest={false} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      <pointLight color={0xff3333} intensity={2.5} distance={10} position-y={1.0} />
      <Billboard position={[0, 1.55, 0]} follow>
        <mesh renderOrder={1000}>
          <circleGeometry args={[0.24, 20]} />
          <meshBasicMaterial color={0xff5555} transparent opacity={0.7} depthTest={false} depthWrite={false} />
        </mesh>
      </Billboard>
      <Billboard position={[0, 2.2, 0]} follow>
        <sprite scale={[3, 0.7, 1]} renderOrder={1001}>
          <spriteMaterial map={texture} transparent depthWrite={false} depthTest={false} />
        </sprite>
      </Billboard>
    </group>
  )
}

// ===== Main DrillDown View =====
export default function DrillDownView() {
  const navigate = useNavigate()
  const { roomId } = useParams()
  const { rooms, sensorNodes, occupants } = useDashboardStore()
  const normalizedRoomId = roomId?.toUpperCase()
  const currentView = (normalizedRoomId ?? 'all') as DrillViewKey

  if (!['all', 'A', 'B', 'C'].includes(currentView)) {
    return <Navigate to="/drill" replace />
  }

  const roomA = rooms.find((r) => r.id === 'A')
  const roomB = rooms.find((r) => r.id === 'B')
  const roomC = rooms.find((r) => r.id === 'C')

  if (!roomA || !roomB || !roomC) {
    return null
  }

  const verdictMap: Record<DrillViewKey, { text: string; cls: string }> = {
    all: { text: 'NOT_CLEAR', cls: 'verdict-notclear' },
    A: { text: roomA.verdict === 'not_clear' ? 'NOT_CLEAR' : 'CLEAR', cls: roomA.verdict === 'not_clear' ? 'verdict-notclear' : 'verdict-clear' },
    B: { text: roomB.verdict === 'not_clear' ? 'NOT_CLEAR' : 'CLEAR', cls: roomB.verdict === 'not_clear' ? 'verdict-notclear' : 'verdict-clear' },
    C: { text: roomC.verdict === 'not_clear' ? 'NOT_CLEAR' : roomC.verdict === 'clear' ? 'CLEAR' : 'UNKNOWN', cls: roomC.verdict === 'not_clear' ? 'verdict-notclear' : roomC.verdict === 'clear' ? 'verdict-clear' : 'verdict-unknown' },
  }
  const titles: Record<DrillViewKey, string> = {
    all: '전체 가상화 · 3D 뷰',
    A: '방 A (거실) · 상세 분석',
    B: '방 B (안방) · 상세 분석',
    C: '방 C (부엌) · 상세 분석',
  }

  const visibleOccupants = currentView === 'all' ? occupants : occupants.filter((occupant) => occupant.room === currentView)
  const selectedOccupant = currentView === 'all' ? null : occupants.find((o) => o.room === currentView)

  return (
    <section className="screen-enter">
      <div className="drill-header">
        <div className="drill-header-left">
          <button type="button" className="back-btn" onClick={() => navigate('/disaster')}>← 뒤로</button>
          <span className="drill-title" id="drillTitleText">{titles[currentView]}</span>
        </div>
        <div className="nav-pills" style={{ gap: 4 }}>
          {['all', 'A', 'B', 'C'].map((key) => (
            <button
              type="button"
              key={key}
              className={`nav-pill${currentView === key ? ' active' : ''}`}
              onClick={() => navigate(key === 'all' ? '/drill' : `/drill/${key}`)}
            >
              {key === 'all' ? '전체' : `방 ${key}`}
            </button>
          ))}
        </div>
        <span className={`verdict-badge ${verdictMap[currentView]?.cls}`}>
          {verdictMap[currentView]?.text}
        </span>
      </div>

      <div className="drill-grid">
        <div className="canvas-container">
          <Canvas
            camera={{ position: [0, 12, 11], fov: 45 }}
            gl={{ antialias: true }}
            style={{ background: '#040a14' }}
          >
            <ambientLight intensity={0.3} />
            <directionalLight position={[5, 10, 5]} intensity={0.4} />
            <fog attach="fog" args={['#040a14', 20, 40]} />
            <CameraController target={currentView} />
            <ApartmentWalls />
            <EntranceMarker />
            <InteriorDoors />
            <RoomSizeLabels currentView={currentView} />
            <ModuleNodes currentView={currentView} sensorNodes={sensorNodes} />
            <HeatmapField currentView={currentView} occupants={visibleOccupants} roomVerdicts={rooms} />
            {visibleOccupants.map((occ) => (
              <HumanFigure key={occ.id} occupant={occ} />
            ))}
          </Canvas>
          <div style={{ position: 'absolute', bottom: 8, left: 0, right: 0, textAlign: 'center', fontSize: 9, color: 'var(--text-dim)', fontFamily: 'var(--font-mono)', pointerEvents: 'none' }}>
            마우스 드래그 · 회전 | 스크롤 · 줌 | 우클릭 · 이동
          </div>
        </div>

        {/* Layer Stack */}
        <div className="layer-stack">
          <div className="glass layer-card">
            <span className="layer-badge layer-a-badge">Layer A</span>
            <span className="layer-timestamp">재난 5분 전 snapshot</span>
            <div className="layer-title">OCCUPIED · 2명 추정</div>
          </div>
          <div className="glass layer-card">
            <span className="layer-badge layer-b-badge">Layer B</span>
            <span className="layer-timestamp">현재 · motion 우선</span>
            <div className="layer-detail">
              <span className="key">motion_detected</span>
              <span className="val" style={{ color: 'var(--clear)' }}>true</span>
            </div>
            <div className="layer-detail">
              <span className="key">likelihood</span>
              <span className="val" style={{ color: '#fca5a5' }}>
                {selectedOccupant ? selectedOccupant.likelihood.toFixed(2) : occupants[0]?.likelihood.toFixed(2)}
              </span>
            </div>
          </div>
          <div className="glass heatmap-legend">
            <h4>Likelihood Heatmap + 재실자</h4>
            <div className="legend-bar" />
            <div className="legend-labels">
              <span>0.0 정적</span><span>0.5</span><span>1.0 긴급 판정</span>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
