# Hardware Diagram

## 전체 배선도

> 배선도 이미지 또는 상세 다이어그램을 여기에 추가할 것.

## 구성 요소별 핀맵

### ESP32-S3 (occupancy-node tx / rx)

| 핀 | 연결 대상 | 용도 |
|---|---|---|
| - | - | 작성 예정 |

### ESP32-C3 (fire-detection-node)

| 핀 | 연결 대상 | 용도 |
|---|---|---|
| GPIO x | DS18B20 DATA | OneWire 온도 센서 |
| GPIO x | MQ-2 AOUT | 가스 농도 ADC 입력 |

## 전원 구성

- TP4056 모듈로 3.7V 리튬 배터리 충전
- 각 노드 독립 전원 운용
