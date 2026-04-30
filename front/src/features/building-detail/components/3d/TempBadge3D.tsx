import { Html } from '@react-three/drei'

type Props = {
  tmp: number
  canvasWidth: number
  canvasHeight: number
}

export function TempBadge3D({ tmp, canvasWidth, canvasHeight }: Props) {
  return (
    <Html position={[canvasWidth - 0.5, 0.3, canvasHeight - 0.5]} center>
      <div
        style={{
          background: 'rgba(15,22,35,0.8)',
          border: '1px solid #2A3F5A',
          borderRadius: 4,
          padding: '2px 6px',
          fontSize: 11,
          color: '#8BAAC8',
          whiteSpace: 'nowrap',
          backdropFilter: 'blur(4px)',
        }}
      >
        {tmp.toFixed(1)}°C
      </div>
    </Html>
  )
}
