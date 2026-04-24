# occupancy-node — ESP32-S3 재실 감지 노드

tx/rx 두 펌웨어 프로젝트로 구성되며, 쌍으로 배치하여 WiFi CSI 기반 재실 감지를 수행한다.

## tx — 신호 송신 노드

WiFi 패킷을 주기적으로 송신하여 rx 노드가 CSI를 측정할 수 있는 환경을 만든다.

| 폴더 | 역할 |
|---|---|
| `signal-transmitter` | WiFi 패킷 주기적 송신 |
| `node-sync` | seq_num 생성·관리 |
| `config` | 채널, 송신 주기 등 설정 |

## rx — CSI 수신·측정 노드

tx가 보낸 패킷에서 CSI를 추출·처리하고, 결과를 Raspberry Pi로 전송한다.

| 폴더 | 역할 |
|---|---|
| `csi-measurement` | CSI 수집·진폭·위상 처리 |
| `baseline-storage` | 평시 베이스라인 NVS 저장·로드 |
| `node-sync` | 802.11 헤더(tx_mac + seq_num) 기반 패킷 정렬 |
| `data-uplink` | UDP로 Raspberry Pi 전송 |
| `config` | 서버 IP, 채널 등 설정 |

## shared

tx·rx가 공유하는 WiFi SSID, 서버 IP 등 공통 설정값.

## 빌드

```bash
# tx 또는 rx 디렉토리 안에서 실행
idf.py build
idf.py flash monitor
```
