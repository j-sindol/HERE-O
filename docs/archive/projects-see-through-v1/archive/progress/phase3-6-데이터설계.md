# Phase 3-6: 데이터 설계 ERD (베이스라인)

> ⚠️ **이 문서는 superseded. 현재 공식 기준은 [phase3-6-데이터설계-v2.md](../../progress/phase3-6-데이터설계-v2.md)**.
> breathing_bpm / triage / person_id 컬럼 제거, Layer A/B/E + baseline/residual/fingerprint 테이블 추가.

> **상태**: 베이스라인 확정 (04/08) — 상세 기획 확정 후 업데이트 예정

---

## ERD

```mermaid
erDiagram
    SESSION ||--o{ NODE_STATUS : has
    SESSION ||--o{ DETECTION_EVENT : has
    SESSION ||--o{ CSI_LOG : has
    SESSION ||--o{ ALERT : has
    SESSION ||--o| CALIBRATION : has
    SESSION {
        int id PK
        datetime start_time
        datetime end_time
        string status
        int node_count
    }
    NODE_STATUS {
        int id PK
        int session_id FK
        int node_id
        string mac_address
        float rssi
        int battery_pct
        string connection_state
        datetime updated_at
    }
    DETECTION_EVENT {
        int id PK
        int session_id FK
        datetime timestamp
        int person_id
        string zone
        string state
        float breathing_bpm
        float breathing_confidence
        string triage
    }
    CALIBRATION {
        int id PK
        int session_id FK
        datetime created_at
        blob baseline_data
        int frame_count
    }
    CSI_LOG {
        int id PK
        int session_id FK
        int node_id
        datetime timestamp
        blob csi_frame
    }
    ALERT {
        int id PK
        int session_id FK
        datetime timestamp
        string alert_type
        string message
        int person_id
    }
```

## 테이블 요약

| 테이블 | 용도 | 비고 |
|--------|------|------|
| SESSION | 스캔 세션 | 시작/종료, 노드 수 |
| NODE_STATUS | 노드 상태 | MAC, RSSI, 배터리, 연결 |
| DETECTION_EVENT | 감지 이벤트 | 인원, 영역, 상태, 호흡, 트리아지 |
| CALIBRATION | 캘리브 기준선 | 바이너리 데이터 |
| CSI_LOG | CSI 원시 로그 | 노드별 프레임, 용량 주의 |
| ALERT | 경보 이력 | 유형, 메시지 |

## 저장 전략

```
실시간: 메모리 Ring Buffer (최근 10초)
영구:   MySQL (세션, 감지, 경보)
CSI 원시: 선택적 저장 (270MB/시간, 시연은 충분)
```
