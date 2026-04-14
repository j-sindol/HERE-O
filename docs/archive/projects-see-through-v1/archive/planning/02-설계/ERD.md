# ERD (데이터베이스 설계)

> **버전**: 베이스라인 (04/08)  
> **원본**: [progress/phase3-6-데이터설계.md](../../progress/phase3-6-데이터설계.md)

---

## ERD

```mermaid
erDiagram
    SESSION ||--o{ NODE_STATUS : has
    SESSION ||--o{ ZONE_EVENT : has
    SESSION ||--o{ CSI_LOG : has
    SESSION ||--o{ ALERT : has
    SESSION ||--o| CALIBRATION : has
    SESSION {
        int id PK
        datetime start_time
        datetime end_time
        string status
        int configured_node_count
        int connected_node_count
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
    ZONE_EVENT {
        int id PK
        int session_id FK
        datetime timestamp
        string zone
        float occupancy_score
        string motion_state
        bool respiration_detected
        float breathing_bpm
        float confidence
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
        string zone
    }
```

## 테이블 요약

| 테이블 | 용도 |
|--------|------|
| SESSION | 스캔 세션 메타 |
| NODE_STATUS | 노드 연결/배터리 |
| ZONE_EVENT | 영역 단위 감지 이벤트 |
| CALIBRATION | 캘리브 기준선 |
| CSI_LOG | CSI 원시 (선택적 저장) |
| ALERT | 경보 이력 |

## 저장 정책

- 필수: `SESSION`, `NODE_STATUS`, `CALIBRATION`, 최근 `ZONE_EVENT`
- 선택: 세션 요약 로그
- 후순위: 원시 `CSI_LOG` 전체 저장

## 저장량 메모

원시 CSI 전량 저장은 노드 수와 세션 시간에 따라 빠르게 증가하므로, MVP에서는 선택 저장을 기본으로 한다.
