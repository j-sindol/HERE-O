import { Billboard, Text } from '@react-three/drei'

type Props = {
  x: number
  y: number
  label: string
  confidence: number
}

export function PersonMarker3D({ x, y, label, confidence }: Props) {
  const alpha = Math.max(0.5, confidence)
  return (
    <Billboard position={[x, 0.9, y]}>
      <mesh>
        <circleGeometry args={[0.38, 20]} />
        <meshBasicMaterial color="#4DD0A0" transparent opacity={alpha * 0.9} />
      </mesh>
      {/* Person icon */}
      <Text
        fontSize={0.38}
        anchorX="center"
        anchorY="middle"
        position={[0, 0.04, 0.01]}
        color="white"
      >
        P
      </Text>
      {/* Zone label */}
      <Text
        fontSize={0.28}
        anchorX="center"
        anchorY="top"
        position={[0, -0.48, 0.01]}
        color="#4DD0A0"
      >
        {label}
      </Text>
    </Billboard>
  )
}
