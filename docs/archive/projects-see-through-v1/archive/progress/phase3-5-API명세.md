# Phase 3-5: API 명세 (베이스라인)

> ⚠️ **이 문서는 superseded. 현재 공식 기준은 [phase3-5-API명세-v2.md](../../progress/phase3-5-API명세-v2.md)**.
> breathing.bpm / triage / person_id 필드는 제거되고, 평시/재난 두 채널 구조로 재설계됨.

> **상태**: 베이스라인 확정 (04/08) — 상세 기획 확정 후 업데이트 예정

---

## REST API

| Method | Path | 설명 |
|--------|------|------|
| POST | `/api/scan/start` | 스캔 시작 (캘리브레이션 트리거) |
| POST | `/api/scan/stop` | 스캔 종료 |
| GET | `/api/scan/status` | 현재 스캔 상태 |
| GET | `/api/nodes` | 노드 목록 + 연결/배터리 상태 |
| GET | `/api/nodes/{id}` | 개별 노드 상태 |
| POST | `/api/calibrate` | 재캘리브레이션 |
| GET | `/api/detections` | 현재 감지 인원 목록 |
| GET | `/api/sessions` | 세션 이력 |
| GET | `/api/sessions/{id}/replay` | 리플레이 데이터 (도전) |

## WebSocket

| 경로 | 방향 | 데이터 | 주기 |
|------|------|--------|------|
| `/ws/detection` | S→C | 감지 결과 (인원, 위치, 상태, 호흡, 히트맵) | 50ms |
| `/ws/nodes` | S→C | 노드 상태 업데이트 | 1초 |
| `/ws/alerts` | S→C | 경보 이벤트 | 발생 시 |
| `/ws/csi-raw` | S→C | CSI 원시 파형 (디버그) | 50ms |

## 메시지 포맷 (초안)

```json
{
  "timestamp": 1712567890123,
  "persons": [
    {
      "id": 1,
      "zone": "B",
      "state": "ACTIVE",
      "breathing": { "detected": true, "bpm": 16, "confidence": 0.82 },
      "triage": "GREEN"
    }
  ],
  "heatmap": [18개 float, 3x3x2 블록, 0.0~1.0]
}
```
