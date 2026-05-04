import { useEffect, useRef } from 'react'
import { OrbitControls } from '@react-three/drei'
import { useThree } from '@react-three/fiber'
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib'

type Props = {
  center: [number, number]  // [x, z] polygon center
  mode?: 'top' | 'orbit'   // default: 'orbit'
  enabled?: boolean         // false while dragging an ESP marker
}

export function CameraRig({ center, mode = 'orbit', enabled = true }: Props) {
  const { camera } = useThree()
  const controlsRef = useRef<OrbitControlsImpl>(null)
  const [cx, cz] = center

  // Initial camera placement
  useEffect(() => {
    if (mode === 'top') {
      camera.position.set(cx, 22, cz)
    } else {
      camera.position.set(cx - 2, 14, cz + 12)
    }
    camera.lookAt(cx, 0, cz)
    controlsRef.current?.target.set(cx, 0, cz)
    controlsRef.current?.update()
  // Only re-position when mode or center changes
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, cx, cz])

  return (
    <OrbitControls
      ref={controlsRef}
      enabled={enabled}
      enableRotate={mode === 'orbit'}
      enablePan={true}
      enableZoom={true}
      maxPolarAngle={Math.PI / 2.1}
      minDistance={3}
      maxDistance={40}
      target={[cx, 0, cz]}
    />
  )
}
