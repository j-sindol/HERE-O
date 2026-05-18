export type RpiNode = {
  rpiDeviceId: string
}

export type EspNode = {
  espNum: number
  /** HOME 도면 컨테이너 기준 정규화 X 좌표 (0~1). Sprint 6에서 polygon 절대 좌표에서 전환됨. */
  x: number
  /** HOME 도면 컨테이너 기준 정규화 Y 좌표 (0~1). */
  y: number
}

export type FireSensor = {
  serialNumber: string
}
