# occupancy-node — ESP32-S3 재실 감지 노드

## 동작 흐름

1. 부팅 시 NVS에서 베이스라인 CSI 로드
2. Tx/Rx 스위칭 구조로 주기적 CSI 수집
3. 802.11 헤더(tx_mac + seq_num)로 다중 노드 패킷 정렬
4. UDP로 Raspberry Pi 전송

## 하드웨어

- ESP32-S3 DevKit
- 2.4GHz 외장 안테나
- TP4056 + 3.7V 리튬 배터리 (또는 USB)

## 빌드

```bash
idf.py build
idf.py flash monitor
```
