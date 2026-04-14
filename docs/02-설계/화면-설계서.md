# Phase 3-4: 화면 설계 v2

> **상태**: v2 확정 (04/13) — D10~D20 기반
> **이전 버전**: `phase3-4-화면설계.md` (v1, Observatory 기반 방향 — supersede됨)
> **상위 문서**: `../planning/STRATEGY_RESET_v2.md` / `../planning/01-기획/PRD_v2.md`

---

## 1. v1에서 폐기된 결정

| v1 결정 (04/08) | v2 처리 |
|---|---|
| D12 v1: Observatory HTML + Three.js 시네마틱 기반 | **폐기**. 제품 메시지(보수적 보조 정보)와 충돌 |
| 홀로그램 패널 5개 (서브캐리어·바이탈·위상·수렴 엔진 등) | 전부 제거. wow 중심이라 P5 Data Minimization과 역방향 |
| 13개 시나리오 프리셋 | 제거 |
| Three.js 3D 시네마틱 | MVP 제외. 재난 모드 blocks heatmap만 간단 3D |

---

## 2. v2 UI 기술 스택

- **프론트엔드**: React + Vite
- **상태관리**: Zustand (RuView `ui/mobile/`의 `poseStore` 패턴 재사용)
- **스타일**: Tailwind or 토큰 기반 (RuView `theme/` 포팅)
- **컴포넌트 재사용 (RuView → 포팅)**:
  - `OccupancyGrid` (zone heatmap)
  - `FloorPlanSvg` (방 레이아웃)
  - `SparklineChart` (residual trend)
  - `StatusDot` (normal/occupied/changed 배지)
  - `AlertCard` / `AlertList` (explanation panel)
  - `ConnectionBanner` (센서 연결 상태)
- **3D drill-down**: Three.js 또는 단순 SVG grid (4~6 블록 heatmap 수준)

---

## 3. 화면 목록

### 3-1. 소방관 대시보드 (메인)

1. **로컬 AP 접속 화면** (최초)
   - QR 스캔 결과 안내
   - 2시간 토큰 발급 알림

2. **종합 대시보드**
   - 상단: 재난 경과 시간 타이머, 모듈 생존률, 게이트웨이 상태
   - 중앙: 집 floor plan (방별 색상)
     - 🟢 clear (Layer D 판정 + 신뢰도)
     - 🔴 not_clear
     - ⚪ unknown (모듈 부족 등)
   - 하단: 이벤트 타임라인 + explanation panel

3. **방 클릭 → 3D drill-down**
   - 블록 heatmap (4~6 구간)
   - Layer A snapshot ("5분 전 2명 확인")
   - Layer B 현재 ("움직임 감지, 불확실")
   - Layer E 이동 로그

4. **설정/상태 화면** (부가)
   - 모듈별 alive/RSSI
   - 토큰 만료 시간
   - 수동 종료

### 3-2. 주민 앱 (앰비언트)

- "시스템 상태 OK" 표시 한 줄
- 마지막 self-check 시각
- 초기 72시간 학습 진행률 (설치 직후만)
- **재난 현황은 표시 안 함** (P1, P5)

### 3-3. 설치 마법사 (관리자)

- 방별 모듈 배치 확인
- 초기 72시간 학습 진행 표시 (1초 주기)
- 노드별 연결·RSSI
- 완료 알림

---

## 4. 화면 전환 흐름

### 4-1. 평시 → 재난 전환 (자동)

```
평시 대시보드 (Sleeping)
  ↓ 화재경보기 트리거
  ↓ 500ms 이내
재난 대시보드 (Streaming 200ms)
  ↓ 이벤트 종료 or 주민 원격 취소
평시 대시보드 (Sleeping)
```

### 4-2. 소방관 접근 흐름

```
화재 발생 → 소방관 현장 도착
  ↓ 현관 QR 스캔
로컬 AP 접속 → 토큰 발급
  ↓
종합 대시보드 (200ms 실시간)
  ↓ 방 클릭
3D drill-down
  ↓ 필요 시 뒤로가기
종합 대시보드
```

---

## 5. 시각 요소 규칙

| 요소 | 색상 / 형태 |
|---|---|
| 방 `clear` | 녹색 계열 + ✓ 아이콘 |
| 방 `not_clear` | 붉은색 계열 + ⚠ 아이콘 |
| 방 `unknown` | 회색 + ? 아이콘 |
| Layer A (과거) | 점선 테두리 + "5분 전" 레이블 |
| Layer B (현재) | 실선 테두리 + confidence 바 |
| Layer E 이동 | 화살표 + 타임스탬프 |
| 모듈 alive | 초록 점 |
| 모듈 dead | 회색 점 |
| confidence 낮음 | 줄무늬 패턴 오버레이 |

---

## 6. 보조 텍스트 (explanation panel 예시)

화재 직후 30초 시점:

```
[소방관 대시보드]

방 상태
┌────────────────────────┐
│ 🔴 A방 (거실)           │
│   • 5분 전: 2명 확인     │
│   • 현재: 움직임 감지     │
│   • 이동 기록: A → 복도   │
│   • 판정: NOT CLEAR      │
│                        │
│ 🟢 B방 (안방)           │
│   • 5분 전: 0명          │
│   • 현재: 정지           │
│   • 판정: CLEAR          │
│                        │
│ ⚪ C방 (부엌)           │
│   • 모듈 3개 중 0개 생존  │
│   • 판정: 데이터 부족     │
└────────────────────────┘
```

---

## 7. 접근성·현장 제약

- 버튼 최소 터치 타겟 **48×48 px** (장갑 끼고 조작 가능)
- 주요 색상 **색맹 대응** (빨강·초록 외 형태 차이 병기)
- 텍스트 최소 **16 px** (먼 거리 인식)
- 다크 모드 디폴트 (화재 현장 조명 고려)

---

## 8. 프로토타입 범위

- F7 (소방관 대시보드): 메인 대시보드 + 3D drill-down + alert panel
- F10 (주민 앱): 앰비언트 표시만 (간단)
- **설치 마법사는 프로토타입 제외** (시연에 불필요)

---

## 9. Mock 데이터 전략

실제 센서 연동 전, 프로토타입 테스트용 mock:

- `mocks/scenarios/normal.json` — 평시 heartbeat
- `mocks/scenarios/disaster-3rooms.json` — 재난 시나리오 (방 A 점유, B clear, C 데이터 부족)
- `mocks/scenarios/degradation.json` — 모듈 감소 시뮬레이션
- `mocks/mockWebSocketServer.ts` — 시나리오 스트리밍 (20여 줄 Node/Bun 서버)

---

## 10. 관련 문서

- `phase3-5-API명세-v2.md` — 이 화면이 호출/수신하는 API 스펙
- `phase3-6-데이터설계-v2.md` — 저장·조회 데이터 구조
- `../planning/01-기획/PRD_v2.md` — 상위 PRD
