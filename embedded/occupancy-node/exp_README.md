# occupancy-node 작업 메모

이 문서는 `embedded/occupancy-node`의 현재 상태를 빠르게 파악하기 위한 개인용 정리본이다.  
기존 [README.md](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/README.md)는 개요 중심이고, 이 문서는 실제 코드 기준으로 지금 무엇이 동작하는지 적어둔다.

## 1. 현재 구조 한줄 요약

`occupancy-node`는 `tx`와 `rx` 두 역할로 나뉜다.

- `tx`: ESP32-S3가 AP를 띄우고 UDP 브로드캐스트를 주기적으로 보낸다.
- `rx`: `tx` AP에 붙어서 CSI를 수집하고, 802.11 헤더에서 송신 MAC/sequence를 파싱한 뒤 Raspberry Pi로 요약 데이터를 UDP 전송한다.
- `shared`: 두 역할이 같이 쓰는 설정을 관리한다.

핵심은 현재 `rx`가 예전처럼 "UDP payload를 받아서 seq를 맞추는 브리지"가 아니라는 점이다.  
지금은 CSI callback 안에서 실제 802.11 헤더를 파싱해서 `sequence_number`를 얻는다.

## 2. 디렉터리 구조

```text
embedded/occupancy-node/
├─ README.md
├─ README_for_yujin.md
├─ shared/
│  └─ components/
│     └─ node-config/
├─ tx/
│  ├─ main/
│  └─ components/
│     └─ signal-transmitter/
└─ rx/
   ├─ main/
   └─ components/
      ├─ baseline-storage/
      ├─ csi-measurement/
      ├─ data-uplink/
      └─ wifi-frame-sync/
```

문서상 예전 이름으로 남아 있던 `node-sync`는 현재 코드에서는 `wifi-frame-sync`로 정리되어 있다.

## 3. 시작 흐름

### 3.1 `tx` 시작

파일: [tx/main/main.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/tx/main/main.c:1)

실행 순서는 단순하다.

1. NVS 초기화
2. `signal_transmitter_start()` 호출

즉 `tx` 메인은 거의 부트스트랩 역할만 한다.

### 3.2 `rx` 시작

파일: [rx/main/main.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/main/main.c:1)

현재 실행 순서는 아래와 같다.

1. NVS 초기화
2. `esp_netif_init()`
3. `esp_event_loop_create_default()`
4. `wifi_frame_sync_reset()`
5. `baseline_storage_init()`
6. `data_sender_init()`
7. `csi_measurement_start(handle_csi_summary)`

즉 `rx`는 부팅 후 아래 역할을 준비한다.

- frame sync 상태 초기화
- baseline 저장소 namespace 준비
- Raspberry Pi 전송용 UDP socket 준비
- STA로 `tx` AP 접속
- CSI 수집 시작
- 수집된 summary를 uplink로 전달

## 4. 공통 설정

파일:

- [node_config.h](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/shared/components/node-config/include/node_config.h:1)
- [node_config.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/shared/components/node-config/node_config.c:1)

설정은 전부 `shared/components/node-config`에 모여 있다. 현재 코드 기준 주요 값은 다음과 같다.

- AP SSID: `CSI_TEST_AP`
- AP 비밀번호: `12345678`
- Wi-Fi 채널: `11`
- AP 인증: `WIFI_AUTH_WPA2_PSK`
- 최대 연결 수: `8`
- Raspberry Pi 목적지: `70.12.108.101:1234`
- TX startup delay: `3000 ms`
- TX send interval: `100 ms`
- 전력 절약 비활성화: `true`
- CSI debug mode: `OCCUPANCY_CSI_DEBUG_SAMPLE`
- CSI sample pairs: `16`
- TX debug LED: `enabled=true`, `gpio=48`

중요한 점은 TX와 RX가 같은 SSID/비밀번호/채널을 공유하고, uplink 목적지도 여기서 같이 읽는다는 점이다.

## 5. `tx` 쪽 정리

### 5.1 `signal-transmitter`

파일:

- [signal_transmitter.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/tx/components/signal-transmitter/signal_transmitter.c:1)

이 컴포넌트가 하는 일은 아래와 같다.

1. AP 모드 Wi-Fi 초기화
2. 설정값으로 AP 시작
3. STA 접속/해제 이벤트 로그 출력
4. 디버그 LED 초기화 후 ON
5. FreeRTOS task에서 UDP 브로드캐스트를 주기적으로 송신

현재 UDP payload 형식은 다음과 같다.

```text
PING uptime_ms={millis}
```

예전처럼 payload 안에 `seq`를 넣어서 동기화하는 구조는 아니다.  
현재 설계에서는 RX가 UDP payload를 신뢰하지 않고, CSI packet의 실제 802.11 MAC header를 본다.

## 6. `rx` 쪽 정리

### 6.1 `csi-measurement`

파일:

- [csi_measurement.h](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/csi-measurement/include/csi_measurement.h:1)
- [csi_measurement.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/csi-measurement/csi_measurement.c:1)

이 컴포넌트는 RX의 핵심이다.

동작 순서:

1. STA 모드 Wi-Fi 초기화
2. `tx` AP에 접속
3. 접속 완료 시 BSSID를 expected transmitter로 저장
4. promiscuous mode + CSI callback 활성화
5. CSI callback에서 802.11 헤더 파싱
6. expected transmitter와 일치하는 패킷만 통과
7. summary 생성 후 상위 callback으로 전달

현재 summary 구조체 필드는 아래와 같다.

- `source_mac`
- `rssi`
- `sequence_number`
- `csi_len`

즉 지금은 `sequence_hint` 같은 추정값이 아니라, `wifi-frame-sync`가 헤더에서 꺼낸 `sequence_number`를 직접 넣는다.

또한 CSI debug 설정에 따라 raw I/Q 로그도 함께 볼 수 있다.

- `OCCUPANCY_CSI_DEBUG_DISABLED`: I/Q 로그 출력 안 함
- `OCCUPANCY_CSI_DEBUG_SAMPLE`: 앞쪽 일부 pair만 출력
- `OCCUPANCY_CSI_DEBUG_FULL`: 가능한 전체 pair 출력

현재 기본값은 `SAMPLE`, `16 pairs`이다.

### 6.2 `wifi-frame-sync`

파일:

- [wifi_frame_sync.h](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/wifi-frame-sync/include/wifi_frame_sync.h:1)
- [wifi_frame_sync.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/wifi-frame-sync/wifi_frame_sync.c:1)

이 모듈은 이름 그대로 802.11 frame 기반 동기화를 담당한다.

하는 일:

- CSI packet에 포함된 802.11 header 파싱
- transmitter MAC 추출
- sequence control field에서 `sequence_number` 추출
- 현재 연결된 AP BSSID를 expected transmitter로 저장
- 마지막으로 파싱한 frame 정보 캐시

중요한 포인트는 아래다.

- 최소 헤더 길이 `24 bytes` 검사
- transmitter MAC은 `addr2` offset에서 읽음
- sequence number는 sequence control field를 `>> 4` 해서 계산

즉 현재 동기화 기준은 UDP payload가 아니라 무선 프레임 헤더다.

### 6.3 `baseline-storage`

파일:

- [baseline_storage.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/baseline-storage/baseline_storage.c:1)

이름은 크지만 현재 구현은 가볍다.

하는 일:

1. NVS namespace `baseline` 오픈
2. `version` 키 확인
3. 없으면 `version = 1` 저장
4. 있으면 ready 로그 출력

즉 아직 baseline 계산/보정 로직이 들어간 것은 아니고, baseline 데이터를 위한 저장소 namespace만 준비해 둔 상태다.

### 6.4 `data-uplink`

파일:

- [data_uplink.h](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/data-uplink/include/data_uplink.h:1)
- [data_uplink.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/data-uplink/data_uplink.c:1)

이 모듈은 Raspberry Pi 업링크 전송 담당이다.

하는 일:

1. shared config에서 목적지 IP/port 읽기
2. UDP socket 생성
3. CSI summary를 문자열 payload로 포맷
4. `sendto()`로 목적지에 전송

현재 payload 형식:

```text
CSI seq={sequence_number} src={MAC} rssi={value} len={value}
```

즉 지금 Raspberry Pi 쪽으로 넘어가는 데이터는 "raw CSI 전체"가 아니라 summary 문자열이다.

## 7. 현재 전체 데이터 흐름

지금 구조를 한 줄로 쓰면 아래와 같다.

```text
tx가 AP 시작
-> tx가 UDP broadcast 송신
-> rx가 tx AP에 STA로 연결
-> rx가 CSI 수집
-> rx가 802.11 header에서 transmitter MAC + sequence_number 파싱
-> rx가 summary 생성
-> rx가 Raspberry Pi로 UDP 전송
```

즉 현재 `rx`는 "listen -> parse UDP -> extract seq -> forward" 구조가 아니라, "collect CSI -> parse Wi-Fi header -> summarize -> uplink" 구조다.

## 8. 지금 코드에서 봐야 할 우선순위

처음 다시 볼 때는 아래 순서가 효율적이다.

1. [shared/components/node-config/node_config.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/shared/components/node-config/node_config.c:1)
2. [tx/main/main.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/tx/main/main.c:1)
3. [tx/components/signal-transmitter/signal_transmitter.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/tx/components/signal-transmitter/signal_transmitter.c:1)
4. [rx/main/main.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/main/main.c:1)
5. [rx/components/csi-measurement/csi_measurement.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/csi-measurement/csi_measurement.c:1)
6. [rx/components/wifi-frame-sync/wifi_frame_sync.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/wifi-frame-sync/wifi_frame_sync.c:1)
7. [rx/components/data-uplink/data_uplink.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/data-uplink/data_uplink.c:1)

## 9. 수정 포인트 가이드

### AP 이름, 비밀번호, 채널 변경

수정 파일: [node_config.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/shared/components/node-config/node_config.c:1)

### TX 송신 주기나 startup delay 변경

수정 파일: [node_config.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/shared/components/node-config/node_config.c:1)

### TX payload 형식 변경

수정 파일: [signal_transmitter.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/tx/components/signal-transmitter/signal_transmitter.c:1)

### CSI summary 필드 변경

수정 파일: [csi_measurement.h](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/csi-measurement/include/csi_measurement.h:1)

### CSI frame 파싱 기준 변경

수정 파일: [wifi_frame_sync.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/wifi-frame-sync/wifi_frame_sync.c:1)

### Raspberry Pi로 보내는 UDP 문자열 형식 변경

수정 파일: [data_uplink.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/data-uplink/data_uplink.c:1)

### CSI debug 출력량 변경

수정 파일: [node_config.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/shared/components/node-config/node_config.c:1)

## 10. 현재 상태 결론

지금 `occupancy-node`는 예전 브리지 구조보다 단순해졌다.

- `tx`는 AP + 주기적 UDP 송신 담당
- `rx`는 STA 접속 + CSI 수집 + 802.11 헤더 파싱 + summary uplink 담당
- sequence 동기화는 UDP payload가 아니라 Wi-Fi MAC header 기반

즉 지금 문서를 기준으로 이해하면, 최근 작업 내용은 "RX 경로를 실제 CSI/802.11 기반으로 정리하고 uplink를 단순화한 상태"라고 보면 된다.
