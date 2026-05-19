import { db, DUMMY_POLYGON_HOME, DUMMY_POLYGON_FLOOR } from '@/mocks/db'

export function loadSeed(): void {
  const ts = new Date().toISOString()
  const buildingId = 1001
  const FLOOR_PLAN_ID = 4001
  const HOME_PLAN_ID = 4002
  const INCIDENT_ID = 7001
  // homeId 형식: HOME-{buildingId}-{floor02d}{seq02d}
  const TARGET_HOME = 'HOME-1001-1201'

  // ── Building ──────────────────────────────────────────────────────────────
  const floors = Array.from({ length: 12 }, (_, i) => ({
    floorNumber: i + 1,
    floorPlanId: FLOOR_PLAN_ID,
  }))

  db.buildings.set(buildingId, {
    buildingId,
    name: '한빛아파트 101동',
    address: '서울특별시 강남구 테헤란로 123',
    floors,
    activeIncidentId: INCIDENT_ID,
    createdAt: ts,
  })

  // ── Homes (12층 × 4호실) ───────────────────────────────────────────────────
  for (let floor = 1; floor <= 12; floor++) {
    for (let seq = 1; seq <= 4; seq++) {
      const floorStr = String(floor).padStart(2, '0')
      const seqStr = String(seq).padStart(2, '0')
      const homeId = `HOME-${buildingId}-${floorStr}${seqStr}`
      db.homes.set(homeId, {
        homeId,
        buildingId,
        floorNumber: floor,
        homeNumber: `${floor}${seqStr}호`,
        homePlanId: null,
        floorPlanZoneId: null,
        rpiDeviceId: null,
        fireSensorSerial: null,
      })
    }
  }

  // ── 1201호 기기 설정 ─────────────────────────────────────────────────────
  const home1201 = db.homes.get(TARGET_HOME)!
  home1201.homePlanId = HOME_PLAN_ID
  home1201.floorPlanZoneId = 'zone-1'
  home1201.rpiDeviceId = 'RPI-MAC-AA:BB:CC:DD:EE:FF'
  home1201.fireSensorSerial = 'FS-E83D-C182-29C4'

  // espNodes key: `${homeId}:${espNum}` — Sprint 6: 좌표는 HOME 도면 컨테이너 기준 0~1 정규화
  db.espNodes.set(`${TARGET_HOME}:1`, { espNum: 1, x: 0.25, y: 0.2, homeId: TARGET_HOME })
  db.espNodes.set(`${TARGET_HOME}:2`, { espNum: 2, x: 0.75, y: 0.3, homeId: TARGET_HOME })
  db.espNodes.set(`${TARGET_HOME}:3`, { espNum: 3, x: 0.4, y: 0.75, homeId: TARGET_HOME })

  // ── Floor plans ───────────────────────────────────────────────────────────
  // Sprint 7: FLOOR plan에 displayOverlayUrl / zoneIndexUrl / zoneIndexMap 는 기본 null (polygon fallback 검증용).
  // 이미지 모드 확인이 필요하면 아래 값들을 실제 이미지 URL로 채워서 시드.
  db.floorPlans.set(FLOOR_PLAN_ID, {
    floorPlanId: FLOOR_PLAN_ID,
    buildingId,
    category: 'FLOOR',
    typeCode: 'A',
    planRef: 'FP-1001-A',
    ocrStatus: 'DONE',
    s3ImageUrl: 'https://mock-s3.example.com/floor_plans/4001/plan.png',
    polygonJson: DUMMY_POLYGON_FLOOR,
    displayOverlayUrl: null,
    zoneIndexUrl: null,
    zoneIndexMap: null,
    createdAt: ts,
    updatedAt: ts,
  })

  db.floorPlans.set(HOME_PLAN_ID, {
    floorPlanId: HOME_PLAN_ID,
    buildingId,
    category: 'HOME',
    typeCode: 'A',
    planRef: 'HP-1001-A',
    ocrStatus: 'DONE',
    s3ImageUrl: 'https://mock-s3.example.com/floor_plans/4002/plan.png',
    polygonJson: DUMMY_POLYGON_HOME,
    displayOverlayUrl: null,
    zoneIndexUrl: null,
    zoneIndexMap: null,
    createdAt: ts,
    updatedAt: ts,
  })

  // ── Baseline ──────────────────────────────────────────────────────────────
  db.baselines.set(TARGET_HOME, {
    homeId: TARGET_HOME,
    baselineVersion: 1,
    calibratedAt: ts,
    nLinks: 6,
    nSubcarriers: 56,
    nModes: 3,
    varianceExplained: 0.861,
    status: 'ACTIVE',
    history: [
      {
        baselineVersion: 1,
        calibratedAt: ts,
        varianceExplained: 0.861,
        status: 'ACTIVE',
        triggerReason: 'INSTALL',
      },
    ],
  })

  // ── Active FIRE incident ──────────────────────────────────────────────────
  const startedAt = new Date(Date.now() - 5 * 60 * 1000).toISOString()
  db.incidents.set(INCIDENT_ID, {
    incidentId: INCIDENT_ID,
    buildingId,
    mode: 'FIRE',
    status: 'ACTIVE',
    startedAt,
    endedAt: null,
    lastUpdatedAt: startedAt,
    endedBy: null,
    ignitionHomeId: TARGET_HOME,
    signalLoss: false,
    snapshots: [],
  })
}
