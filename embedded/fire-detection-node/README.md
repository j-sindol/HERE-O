# fire-detection-node — ESP32-C3 화재 감지 노드

occupancy-node와 완전히 독립 동작. 화재 이벤트만 담당.

## 동작 흐름

1. DS18B20(온도), MQ-2(가스 농도) 주기적 수집
2. 임계값 초과 시 즉시 화재 이벤트 패킷 생성
3. UDP로 Raspberry Pi 전송

## 하드웨어

- ESP32-C3
- DS18B20 (OneWire)
- MQ-2 (ADC)
- TP4056 + 3.7V 리튬 배터리 (또는 USB)

## 빌드

```bash
idf.py build
idf.py flash monitor
```
