import { Shape } from 'three'

/** Convert 2D polygon points to THREE.Shape (XY plane). */
export function polygonToShape(points: [number, number][]): Shape {
  const shape = new Shape()
  if (points.length === 0) return shape
  shape.moveTo(points[0][0], points[0][1])
  for (let i = 1; i < points.length; i++) {
    shape.lineTo(points[i][0], points[i][1])
  }
  shape.closePath()
  return shape
}

export function centroid(points: [number, number][]): [number, number] {
  const cx = points.reduce((s, [x]) => s + x, 0) / points.length
  const cy = points.reduce((s, [, y]) => s + y, 0) / points.length
  return [cx, cy]
}
