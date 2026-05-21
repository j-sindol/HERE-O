# Occupancy Node (ESP32-S3)

WiFi CSI 기반 점유 추정용 ESP 노드 문서.
TX/RX 분리 구조와 역할 전환 기반 수집 방식.

## 1. 역할

- TX 노드: CSI 측정을 위한 WiFi 프레임 송신
- RX 노드: CSI 측정/정렬/패킷화 후 Gateway로 UDP 전송
- 역할 전환: TX 이탈 시 RX 승격 및 복귀 제어

## 2. 구조

```text
occupancy-node/
├── tx/
│   └── components/signal-transmitter/
├── rx/
│   ├── components/csi-measurement/
│   ├── components/wifi-frame-sync/
│   ├── components/data-uplink/
│   └── components/baseline-storage/
├── node/                 # 통합 role-control/role-manager 실험 경로
└── shared/components/    # 공통 설정/와이파이 런타임
```

## 3. 빌드/플래시

```bash
# tx 또는 rx 디렉터리에서 실행
idf.py build
idf.py -p <PORT> flash monitor
```

예시 포트: `COM3`(Windows), `/dev/ttyUSB0`(Linux)

## 4. 개발 포인트

- `wifi-frame-sync`에서 `tx_mac`, `seq_num` 정렬
- RX에서 다중 프레임 누적 후 Gateway 전송
- NVS 기반 baseline 저장/복원
- 역할 제어 컴포넌트 분리로 유지보수성 확보

## 5. 담당자

| 이름 | 담당 |
|---|---|
| 박수민 | Occupancy 임베디드 메인 |
| 장유진 | Embedded 연계 및 OCR Fusion 일부 인터페이스 |
| 이준영 | AI/Embedded 연결 및 검증 |
| 이경민 | 초기 테스트 |
