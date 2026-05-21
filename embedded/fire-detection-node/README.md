# Fire Detection Node (ESP32-C3)

화재 이벤트 감지 전용 ESP 노드 문서.
점유 노드와 분리된 독립 MCU 경로.

## 1. 역할

- 온도(DS18B20), 가스(MQ-2) 센서 주기 수집
- 임계치 기반 화재 이벤트 판정
- 이벤트 패킷을 Gateway로 UDP 전송

## 2. 구조

```text
fire-detection-node/
├── src/
│   ├── env-sensing/      # DS18B20/MQ2 수집
│   ├── fire-detection/   # 임계치 판정
│   └── event-uplink/     # 이벤트 전송
├── CMakeLists.txt
├── sdkconfig
└── sdkconfig.defaults.example
```

## 3. 빌드/플래시

```bash
cd embedded/fire-detection-node
idf.py set-target esp32c3
idf.py build
idf.py -p <PORT> flash monitor
```

## 4. 운영 포인트

- Occupancy 경로와 분리된 장애 격리 구조
- 화재 이벤트는 긴급 알림 경로 우선 처리
- 센서 캘리브레이션 값은 현장 기준으로 조정

## 5. 담당자

| 이름 | 담당 |
|---|---|
| 박수민 | Fire node 연동/운영 |
| 이준영 | AI/Embedded 연계 테스트 |
| 이경민 | 초기 테스트 |
