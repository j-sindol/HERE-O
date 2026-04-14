# Phase 4-1: 개발 컨벤션

> **상태**: 확정 (04/08, 팀 내 합의 완료)

---

## Git Convention — 확정

### Branch

```
구조: type/domain/feature-name
예시: feat/embedded/csi-collector
     feat/web/dashboard-layout
     fix/ai/breathing-detection
```

| Type | 설명 |
|------|------|
| feat | 새로운 기능 |
| fix | 버그 수정 |
| refactor | 코드 개선 |
| docs | 문서 |
| test | 테스트 |
| chore | 설정/빌드 |

| Domain | 설명 |
|--------|------|
| web | 프론트엔드 (React, Three.js) |
| ai | 신호처리, 분석 (Python) |
| embedded | ESP32, 펌웨어 (C, ESP-IDF) |
| api | 백엔드 (Java Spring) |

### Commit

```
type: subject (현재형, 50자 이내, 마침표 X)

예시:
  feat: add ESP-NOW broadcast trigger for CSI
  fix: correct RSSI variance threshold
  docs: update hardware purchase list
```

### Branch 전략

```
main → 최종 배포
dev → 개발 통합
type/domain/feature → 작업 브랜치

MR 리뷰 후 LGTM → merge
```

---

## Jira Convention — 확정

### 이슈 구조

```
Epic: [기능명] 큰 단위 목표
Task: type/구체적 작업 내용

Component: BE, FE, AI, INFRA, PLAN
스토리 포인트: 피보나치 (1, 2, 3, 5, 8), 8점 이상 지양
```

### 자동화

```
✓ 상위→하위 컴포넌트/레이블 상속
✓ 상위 완료 → 하위 전체 완료
✓ 하위 전체 완료 → 상위 완료
✓ 진행 중 전환 → 시작 날짜 자동 설정
✓ 하위 SP 변경 → 상위 SP 합산
```
