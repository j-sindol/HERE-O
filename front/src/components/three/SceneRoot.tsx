import { Canvas } from '@react-three/fiber'
import type { ReactNode } from 'react'

type Props = {
  children: ReactNode
  className?: string
}

export function SceneRoot({ children, className = '' }: Props) {
  return (
    <Canvas
      className={className}
      style={{ background: 'var(--color-surface-map)' }}
      gl={{ antialias: true }}
    >
      <ambientLight intensity={0.7} />
      <directionalLight position={[10, 20, 10]} intensity={0.6} castShadow={false} />
      {children}
    </Canvas>
  )
}
