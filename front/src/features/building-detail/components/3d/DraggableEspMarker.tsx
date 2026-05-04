import { useRef } from 'react'
import { DragControls, Text } from '@react-three/drei'
import type { Group } from 'three'

type Props = {
  x: number
  y: number // 2D y = 3D z
  espNum: number
  onDragStart: () => void
  onUpdateEnd: (x: number, z: number) => void
}

export function DraggableEspMarker({ x, y, espNum, onDragStart, onUpdateEnd }: Props) {
  const groupRef = useRef<Group>(null)

  return (
    <DragControls
      dragLimits={[undefined, [0.35, 0.35], undefined]}
      onDragStart={onDragStart}
      onDragEnd={() => {
        if (!groupRef.current) return
        const { x: px, z: pz } = groupRef.current.position
        onUpdateEnd(Math.round(px * 10) / 10, Math.round(pz * 10) / 10)
      }}
    >
      <group ref={groupRef} position={[x, 0.35, y]}>
        <mesh>
          <sphereGeometry args={[0.25, 10, 10]} />
          <meshStandardMaterial color="#F6AD55" emissive="#A04010" emissiveIntensity={0.3} />
        </mesh>
        <Text
          position={[0, 0.46, 0]}
          fontSize={0.26}
          color="#F6AD55"
          anchorX="center"
          anchorY="bottom"
        >
          {espNum}
        </Text>
      </group>
    </DragControls>
  )
}
