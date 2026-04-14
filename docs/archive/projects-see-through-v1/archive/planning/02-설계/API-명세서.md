# API 명세서

> **버전**: 베이스라인 (04/08)  
> **원본**: [progress/phase3-5-API명세.md](../../progress/phase3-5-API명세.md)

---

## REST API

| Method | Path | 설명 |
|--------|------|------|
| POST | `/api/scan/start` | 스캔 시작 |
| POST | `/api/scan/stop` | 스캔 종료 |
| GET | `/api/scan/status` | 스캔 상태 |
| GET | `/api/nodes` | 노드 목록 |
| GET | `/api/nodes/{id}` | 개별 노드 |
| POST | `/api/calibrate` | 재캘리브 |
| GET | `/api/detections` | 감지 영역 상태 |
| GET | `/api/sessions` | 세션 이력 |

## WebSocket

| 경로 | 데이터 | 주기 |
|------|--------|------|
| `/ws/detection` | 감지 결과 + 히트맵 | 50ms |
| `/ws/nodes` | 노드 상태 | 1초 |
| `/ws/alerts` | 경보 | 발생 시 |

## 메시지 포맷

기본 API 모델은 사람 단위가 아니라 영역 단위 결과를 기준으로 한다. 사람 단위 식별과 다중 인원 분리는 후속 확장 기능으로 본다.

```json
{
  "timestamp": 1712567890123,
  "nodeSummary": {
    "connected": 8,
    "configured": 8
  },
  "zones": [
    {
      "zone": "B",
      "occupancyScore": 0.87,
      "state": "ACTIVE",
      "respiration": { "detected": true, "bpm": 16, "confidence": 0.82 }
    }
  ],
  "heatmap": [18개 float, 3×3×2, 0.0~1.0]
}
```
