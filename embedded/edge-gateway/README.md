# edge-gateway — Raspberry Pi Edge Gateway

## 동작 흐름

1. ESP32 노드 UDP 수신·파싱
2. (tx_mac, seq_num) 기준 패킷 정렬·전처리
3. Edge AI 추론 (재실 여부·생존 징후)
4. MQTT로 EC2 서버 전송
5. 네트워크 단절 시 로컬 버퍼 저장 → 복구 후 재전송

## 하드웨어

- Raspberry Pi 4 (권장) 또는 Pi 3B+
- Mosquitto MQTT 브로커 (로컬 설치)

## 실행

```bash
pip install -r requirements.txt
python src/main.py
```
