# occupancy-node 이해용 메모

이 문서는 `embedded/occupancy-node`를 빠르게 읽기 위한 개인용 정리다.
기존 `README.md`는 유지하고, 여기서는 현재 코드 기준 동작만 설명한다.

## 1. 지금 구조 한 줄 요약

`occupancy-node`는 ESP32-S3 두 대를 써서 WiFi CSI를 다루는 하위 센서 계층이다.

- `tx`: AP를 띄우고 UDP `PING`를 주기적으로 보낸다.
- `rx`: AP에 붙어서 CSI를 측정하고, 그 요약을 Raspberry Pi로 UDP 송신한다.
- `shared`: 공통 설정을 모아둔다.

중요한 점은 지금 `rx`가 더 이상 브리지 노드가 아니라는 것이다.
예전처럼 다른 노드의 UDP를 listen해서 다시 forward하지 않고, CSI 측정 후 RPi로만 단일 송신한다.

## 2. 폴더 구조

```text
embedded/occupancy-node/
├─ tx/
│  ├─ main/
│  └─ components/
│     ├─ signal-transmitter/
│     └─ node-sync/
├─ rx/
│  ├─ main/
│  └─ components/
│     ├─ csi-measurement/
│     ├─ baseline-storage/
│     ├─ data-uplink/
│     └─ node-sync/         # 현재 rx 메인 흐름에서는 사실상 미사용
└─ shared/
   └─ components/
      └─ node-config/
```

## 3. 가장 먼저 볼 파일

### 3.1 tx 시작점

파일: [tx/main/main.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/tx/main/main.c:16)

하는 일은 단순하다.

1. NVS 초기화
2. `signal_transmitter_start()` 호출

즉 `tx`는 송신 전용이다.

### 3.2 rx 시작점

파일: [rx/main/main.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/main/main.c:18)

현재 실행 순서는 아래와 같다.

1. NVS 초기화
2. `baseline_storage_init()`
3. `data_sender_init()`
4. `data_sender_start_sequence_listener()`
5. `csi_measurement_start(handle_csi_summary)`

즉 `rx`는 아래만 맡는다.

- CSI 측정 시작
- baseline 저장소 준비
- RPi 송신 채널 준비
- tx sequence 수신 채널 준비
- 측정 결과를 RPi로 UDP 송신

예전처럼 UDP listener를 띄우는 단계는 이제 없다.

### 3.3 공통 설정

파일:

- [node_config.h](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/shared/components/node-config/include/node_config.h:1)
- [node_config.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/shared/components/node-config/node_config.c:1)

현재 주요 설정은 아래처럼 나뉜다.

- AP 설정
- STA 설정
- TX UDP 설정
- RPi 송신 목적지 설정
- Radio 설정
- CSI debug 설정

현재 값 예시:

- AP SSID: `CSI_TEST_AP`
- AP 비밀번호: `12345678`
- WiFi 채널: `11`
- TX broadcast: `192.168.4.255:1234`
- RPi 목적지: `70.12.108.101:1234`
- CSI debug 기본값: `SAMPLE`

## 4. tx 쪽 컴포넌트 설명

### 4.1 `signal-transmitter`

파일:

- [signal_transmitter.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/tx/components/signal-transmitter/signal_transmitter.c:1)

이 컴포넌트가 하는 일:

1. ESP32를 `WIFI_MODE_AP`로 올린다.
2. SSID, 비밀번호, 채널로 AP를 시작한다.
3. FreeRTOS task를 만들어 UDP broadcast를 주기적으로 보낸다.

현재 payload 형식:

```text
PING seq={번호} tx_mac={AP MAC} uptime_ms={시간}
```

즉 현재 `tx`는 복잡한 프레임 가공 장치가 아니라, CSI 측정을 유도하기 위한 송신 환경 제공 노드에 가깝다.

### 4.2 `node-sync`

파일:

- [node_sync.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/tx/components/node-sync/node_sync.c:1)

이 컴포넌트는 증가하는 sequence를 만든다.

- `node_sync_reset()`
- `node_sync_next_sequence()`

현재는 단순 카운터다.

## 5. rx 쪽 컴포넌트 설명

### 5.1 `csi-measurement`

파일:

- [csi_measurement.h](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/csi-measurement/include/csi_measurement.h:1)
- [csi_measurement.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/csi-measurement/csi_measurement.c:1)

이 컴포넌트가 하는 일:

1. ESP32를 `WIFI_MODE_STA`로 올린다.
2. `tx`가 띄운 AP에 붙는다.
3. 연결되면 CSI 수집 기능을 활성화한다.
4. CSI callback이 들어오면 summary를 만든다.
5. summary를 상위 callback으로 넘긴다.

현재 summary 필드:

- `source_mac`
- `rssi`
- `csi_len`

즉 지금은 예전처럼 `sequence_hint`를 들고 다니지 않는다.
listener/bridge 로직을 제거하면서 `rx` 쪽 sync 의존도도 메인 흐름에서 빠졌다.

추가로 지금은 CSI debug 설정이 있어서 raw I/Q를 터미널에서 볼 수 있다.

- `DISABLED`: summary만 출력
- `SAMPLE`: 앞쪽 N개 I/Q 페어 출력
- `FULL`: 가능한 전체 I/Q 출력

현재 기본값은 `SAMPLE`이다.

### 5.2 `baseline-storage`

파일:

- [baseline_storage.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/baseline-storage/baseline_storage.c:1)

이름은 크지만 현재 구현은 초기화 수준이다.

실제로 하는 일:

1. NVS namespace `baseline` 오픈
2. `version` 키 확인
3. 없으면 `version = 1` 저장
4. 있으면 ready 로그 출력

즉 지금은 baseline 계산 모듈이 아니라 baseline 저장 공간 준비 모듈이다.

### 5.3 `data-uplink`

파일:

- [data_uplink.h](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/data-uplink/include/data_uplink.h:1)
- [data_uplink.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/data-uplink/data_uplink.c:1)

이 컴포넌트는 이제 단순하다.
RPi를 향한 단일 UDP 송신만 맡는다.

실제로 하는 일:

1. `node-config`에서 RPi IP/포트를 읽는다.
2. UDP socket을 하나 연다.
3. CSI summary가 들어오면 로그를 남긴다.
4. 아래 형식의 문자열을 RPi로 `sendto()` 한다.

```text
CSI src={MAC} rssi={값} len={길이}
```

즉 예전처럼

- listen 소켓 생성
- 다른 UDP payload 수신
- seq 파싱
- forward 여부 조건 분기

같은 브리지 로직은 전부 제거된 상태다.

### 5.4 `node-sync`

파일:

- [node_sync.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/components/node-sync/node_sync.c:1)

이 폴더는 아직 남아 있지만, 현재 `rx/main` 흐름에서는 사용하지 않는다.
예전 브리지 구조에서는 UDP payload에서 seq를 읽어 CSI와 느슨하게 연결하는 역할이었는데, 단방향 구조로 단순화하면서 메인 경로에서는 빠졌다.

즉 지금 읽을 때는 우선순위가 낮다.

## 6. 현재 데이터 흐름

현재 구현 기준 흐름은 아래 한 줄로 보면 된다.

```text
tx가 AP + UDP PING 송신
-> rx가 AP에 연결
-> rx가 CSI 측정
-> rx가 summary/IQ 로그 생성
-> rx가 RPi로 UDP 단일 송신
```

즉 `rx`는 더 이상 중간 브리지 노드가 아니다.

## 7. 왜 예전 rx 로그가 이상하게 보였는가

이전 코드 기준으로는 raw I/Q가 안 보이는 것이 정상이었다.

이유:

1. `csi_measurement.c`가 `data->buf`를 출력하지 않고 `len`만 찍고 있었다.
2. 예전에는 `sequence_hint`를 함께 보여줬는데, 이것도 CSI 프레임 자체의 번호가 아니라 최근 UDP `PING seq` 기반 힌트였다.

그래서 보이는 값은 실제 I/Q 샘플이 아니라:

- `src`
- `len`
- `rssi`
- `sequence_hint`

같은 summary뿐이었다.

지금은 이 부분이 바뀌어서, `CSI_DEBUG_SAMPLE` 기준으로 앞쪽 I/Q 페어가 터미널에 보인다.

## 8. 어디부터 보면 되는지

추천 순서:

1. [shared/components/node-config/node_config.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/shared/components/node-config/node_config.c:1)
2. [tx/main/main.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/tx/main/main.c:16)
3. `tx/components/signal-transmitter`
4. [rx/main/main.c](/C:/Users/SSAFY/Desktop/SSAFY_14_yujin/3_free_PJT/0_dev/S14P31A206/embedded/occupancy-node/rx/main/main.c:18)
5. `rx/components/csi-measurement`
6. `rx/components/data-uplink`

## 9. 수정 포인트별 가이드

### AP 이름, 비밀번호, 채널 바꾸기

`shared/components/node-config/node_config.c`

### TX 송신 주기/방식 바꾸기

`tx/components/signal-transmitter`

### CSI 요약 형식 또는 I/Q 로그 방식 바꾸기

`rx/components/csi-measurement`

### RPi로 보내는 UDP payload 형식 바꾸기

`rx/components/data-uplink`

### CSI debug 모드 바꾸기

`shared/components/node-config/node_config.c`

## 10. 한 줄 결론

지금 `occupancy-node`는 예전의 `listen -> parse -> forward`형 브리지 구조가 아니라, `CSI 측정 -> RPi 단일 송신` 구조로 단순화된 상태다.
