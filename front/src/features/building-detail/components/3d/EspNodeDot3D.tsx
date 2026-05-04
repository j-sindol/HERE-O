import { Text } from '@react-three/drei'

type Props = {
  x: number
  y: number
  nodeId: string
}

export function EspNodeDot3D({ x, y, nodeId }: Props) {
  const label = nodeId.split('-').pop() ?? nodeId
  return (
    <group position={[x, 0.35, y]}>
      <mesh>
        <sphereGeometry args={[0.2, 10, 10]} />
        <meshStandardMaterial color="#4E88F6" emissive="#1A3A8F" emissiveIntensity={0.4} />
      </mesh>
      <Text
        position={[0, 0.42, 0]}
        fontSize={0.26}
        color="#4E88F6"
        anchorX="center"
        anchorY="bottom"
      >
        {label}
      </Text>
    </group>
  )
}
