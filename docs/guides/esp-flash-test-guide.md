# ESP 플래시 및 테스트 가이드

작성일: 2026-05-11

이 문서는 현재 `embedded/` 구현 기준으로 ESP 펌웨어를 빌드/플래시하고, 기본 동작을 검증하는 절차를 정리한 운영 가이드다.  
대상은 다음 2계열이다.

1. `embedded/occupancy-node`
   - ESP32-S3 기반 occupancy 노드
   - pairing / role switching / CSI uplink 검증 포함

2. `embedded/fire-detection-node`
   - ESP32-C3 기반 화재 감지 노드
   - 센서 판독 / MQTT uplink 검증 포함

---

## 1. 적용 범위

이 문서는 다음 상황을 기준으로 작성했다.

- 개발 OS: Windows + PowerShell
- ESP-IDF: `v5.5.4`
- Python: `3.11+`
- occupancy-node 타겟: `esp32s3`
- fire-detection-node 타겟: `esp32c3`

주의:

- 현재 repo에는 과거 문서가 일부 남아 있고, 몇몇 README는 현재 파일 구조와 차이가 있다.
- 실제 절차는 이 문서와 현재 코드 기준으로 진행하는 것이 안전하다.

---

## 2. 사전 준비

## 2.1 필수 설치

필수 항목:

- ESP-IDF `v5.5.4`
- Python `3.11+`
- PowerShell
- USB 시리얼 드라이버
  - CP210x 또는 CH340 계열

ESP-IDF 설치 참고:

- https://docs.espressif.com/projects/esp-idf/en/stable/esp32/get-started/windows-setup.html

---

## 2.2 PowerShell 실행 정책

ESP-IDF 환경 로드를 위해 PowerShell 실행 정책이 막혀 있으면 해제해야 한다.

관리자 PowerShell에서:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

---

## 2.3 ESP-IDF 환경 로드

PowerShell 세션마다 ESP-IDF 환경을 먼저 로드한다.

예시:

```powershell
. C:\Espressif\frameworks\esp-idf-v5.5.4\export.ps1
```

검증:

```powershell
idf.py --version
python --version
```

---

## 2.4 COM 포트 확인

장치 관리자 또는 PowerShell로 COM 포트를 확인한다.

예시:

```powershell
Get-CimInstance Win32_SerialPort | Select-Object DeviceID,Name
```

이후 아래 가이드의 `COM3`는 실제 포트로 바꿔 사용한다.

---

## 3. 프로젝트별 위치와 타겟

| 프로젝트 | 경로 | MCU 타겟 |
|---|---|---|
| occupancy-node | `embedded/occupancy-node/node` | `esp32s3` |
| fire-detection-node | `embedded/fire-detection-node` | `esp32c3` |

주의:

- `occupancy-node`는 `node/`, `tx/`, `rx/`, `shared/`로 나뉘지만 실제 진입점과 빌드 작업 기준은 `embedded/occupancy-node/node`를 먼저 보는 것이 좋다.
- `shared` 컴포넌트는 상대 경로로 연결되어 있으므로 반드시 해당 프로젝트 루트에서 빌드해야 한다.

---

## 4. occupancy-node 플래시 절차

## 4.1 작업 디렉터리 이동

```powershell
cd embedded\occupancy-node\node
```

---

## 4.2 타겟 설정

최초 1회 또는 타겟이 꼬였을 때:

```powershell
idf.py set-target esp32s3
```

---

## 4.3 sdkconfig 생성 또는 갱신

최초 진입 시:

```powershell
idf.py menuconfig
```

설정을 변경하지 않아도 한 번 저장 후 나오면 `sdkconfig`가 생성된다.

---

## 4.4 빌드

```powershell
idf.py build
```

빌드 실패 시 먼저 확인할 것:

- ESP-IDF 버전이 `v5.5.4`인지
- 현재 디렉터리가 `embedded/occupancy-node/node`인지
- 이전 빌드 캐시가 꼬였는지

필요 시 fullclean:

```powershell
idf.py fullclean
idf.py build
```

---

## 4.5 플래시 및 모니터

```powershell
idf.py -p COM3 flash monitor
```

종료:

- `Ctrl + ]`

---

## 4.6 occupancy-node 첫 부팅 시 기대 로그

주요 로그 예시:

- `booting as RX`
- `onboarded=false` 또는 `onboarded=true`
- `config: role=...`
- `command listener on port 5002`
- `discovery listener on port 9000`
- `HELLO: ...`

의미:

- `onboarded=false`
  - 아직 provisioning/pairing 전 상태

- `onboarded=true`
  - 이전 onboarding 정보가 살아 있어 운영 AP/serial/esp_num을 알고 있는 상태

---

## 5. occupancy-node 테스트 절차

## 5.1 단일 보드 기본 점검

목적:

- 펌웨어 부팅
- 버튼 입력
- role_control task 정상 기동

확인 항목:

- 부팅 직후 panic/reboot loop가 없는지
- pairing button short press 로그가 나오는지
- long press 시 role state clear 후 재부팅하는지

확인 로그 예시:

- `pair button pressed`
- `pair button released after ... ms`
- `button press: ...`
- `long press: cleared role state -> restarting as RX`

---

## 5.2 provisioning / pairing 검증

전제:

- RPi 쪽 `edge-gateway`가 실행 중이어야 함
- gateway가 `home-assignment`를 받아 pairing armed 상태여야 함

절차:

1. occupancy-node 부팅
2. gateway 실행
3. short press
4. ESP 로그에서 provisioning/pairing 관련 로그 확인
5. gateway 로그에서 pairing 진행 상황 확인

ESP 쪽 기대 로그:

- `PROVISION_AND_PAIR_REQUEST`
- `onboarding saved: ...`
- `pairing complete: esp_num=...`

gateway 쪽 기대 로그:

- `pairing armed (...)`
- `provision request: mac=...`
- `PROVISION_AND_PAIR_RESPONSE sent: ...`
- `paired esp_num=... -> mac=...`

---

## 5.3 initial TX 선택 검증

전제:

- pairing된 노드가 2개 이상

절차:

1. 모든 노드를 pairing
2. 마지막으로 한 번 더 원하는 노드의 버튼 short press
3. gateway에서 initial TX selection 확인

gateway 기대 로그:

- `initial TX selected: esp_num=... mac=...`
- `initial TX finalized -> relay closed`

ESP 기대 로그:

- 임시 `HELLO(role=TX)` 광고
- 이후 `SET_ROLE` 또는 `SWITCH_ROLE`에 따른 role 반영

---

## 5.4 CSI uplink 검증

전제:

- 최소 1 TX + 1 RX
- RPi `edge-gateway` 실행 중
- 올바른 AP/network 연결 상태

gateway 기대 로그:

- `CSI receiver on UDP 5001`
- `node registered: ...`
- `rx active: esp_num=...`
- `csi rx stats: ...`

추가 확인:

- raw CSI 저장 파일 생성 여부
  - `${RAW_CSI_COLLECTIONS_DIR}/service_raw/...`

---

## 5.5 TX rotation 검증

전제:

- paired node 2개 이상
- gateway mode가 `FIRE`, `RESCUE`, 또는 `BASELINE_LEARNING`

gateway 기대 로그:

- `SWITCH_ROLE: tx=... rx=...`
- `RX ready observed: ...`
- `TX rotated: ...`
- `frame set complete: ...`

중요:

- 현재 rotation은 `SWITCHING_MODE`에 따라 `time` 또는 `frame` 기준으로 돈다.
- frame 기반이면 `FrameGrouper` completeness가 중요하다.

---

## 6. fire-detection-node 플래시 절차

## 6.1 작업 디렉터리 이동

```powershell
cd embedded\fire-detection-node
```

---

## 6.2 타겟 설정

```powershell
idf.py set-target esp32c3
```

---

## 6.3 sdkconfig 준비

최초 1회:

```powershell
idf.py menuconfig
```

---

## 6.4 빌드

```powershell
idf.py build
```

---

## 6.5 플래시 및 모니터

```powershell
idf.py -p COM3 flash monitor
```

---

## 7. fire-detection-node 테스트 절차

## 7.1 센서 기본 로그 확인

부팅 후 기대 로그:

- `Serial: FS-MAC-...`
- `Connecting to SSID: [...]`
- `[GAS] raw=...`
- `[TEMP] ... C`

즉시 확인할 것:

- MQ-2 raw 값이 계속 0 또는 비정상 고정인지
- DS18B20이 지속적으로 read error를 내는지

---

## 7.2 Wi-Fi / MQTT / home-assignment 확인

기대 로그:

- `WiFi connected to [...]`
- `NTP synced`
- `MQTT connected`
- `Subscribed: hereo/device/.../home-assignment`
- `home_id assigned: ...`

중요:

- `home_id`를 받기 전에는 firealarm이 전송되지 않는다.

---

## 7.3 화재 이벤트 검증

코드상 화재 판정 조건:

- `temperature >= threshold`
- 또는 `gas_detected == true`

기대 로그:

- `[ALERT] FIRE DETECTED`
- `Firealarm sent`

주의:

- 이미 `s_fire_active == true` 상태이면 같은 trigger에 대해 재발행하지 않는다.
- 온도/가스 조건이 내려가야 reset된다.

---

## 8. 단위 테스트 절차

## 8.1 fire-detection 단위 테스트

현재 repo에 실제 단위 테스트가 있는 쪽은 fire-detection 쪽이다.

관련 파일:

- `embedded/fire-detection-node/components/fire-detection/test/test_fire_detection.c`
- `embedded/fire-detection-node/test_apps/unit_tests/main/main.c`

작업 디렉터리:

```powershell
cd embedded\fire-detection-node\test_apps\unit_tests
```

타겟 설정:

```powershell
idf.py set-target esp32c3
```

빌드:

```powershell
idf.py build
```

플래시 및 실행:

```powershell
idf.py -p COM3 flash monitor
```

기대 테스트:

- `test_below_threshold`
- `test_at_threshold`
- `test_above_threshold`
- `test_just_below_threshold`
- `test_negative_temperature`
- `test_threshold_change`
- `test_gas_triggers_fire`
- `test_gas_and_temp_both_trigger`

성공 기준:

- Unity test summary에서 실패 0건

---

## 8.2 edge-gateway Python 테스트

ESP 플래시와 직접 연결되진 않지만 pairing 로직 확인에 유용하다.

작업 디렉터리:

```powershell
cd embedded\edge-gateway
```

가상환경 및 의존성 설치 후:

```powershell
python -m unittest tests.test_pairing_manager
```

검증 목적:

- pairing_manager의 특정 회귀 방지

---

## 9. 실장비 통합 테스트 추천 순서

가장 현실적인 테스트 흐름은 아래 순서다.

1. occupancy-node 1대 플래시 후 단독 부팅 확인
2. occupancy-node 2대 이상 플래시
3. RPi `edge-gateway` 실행
4. home assignment 수신 확인
5. provisioning / pairing
6. initial TX selection
7. CSI uplink 확인
8. raw CSI 파일 생성 확인
9. mode 전환 후 TX rotation 확인
10. fire-detection-node 플래시
11. fire node MQTT 연결 / home assignment / firealarm 확인

---

## 10. 자주 보는 로그 체크포인트

## occupancy-node

- `booting as RX`
- `onboarded=true/false`
- `PROVISION_AND_PAIR_REQUEST`
- `onboarding saved`
- `pairing complete`
- `SET_ROLE: switching ...`
- `SWITCH_ROLE: I am TX`
- `SWITCH_ROLE: I am RX`
- `CSI enabled successfully`
- `uplink ready: broadcast :5001`

## edge-gateway

- `MQTT connected`
- `home_id: ...`
- `pairing armed (...)`
- `node discovery listening on :9000`
- `node registered: ...`
- `paired esp_num=...`
- `initial TX selected: ...`
- `CSI receiver on UDP 5001`
- `csi rx stats: ...`
- `TX rotated: ...`

## fire-detection-node

- `WiFi connected to [...]`
- `NTP synced`
- `MQTT connected`
- `home_id assigned: ...`
- `[TEMP] ...`
- `[GAS] raw=...`
- `Firealarm sent`

---

## 11. 트러블슈팅

## 11.1 `idf.py`가 안 잡힘

원인:

- ESP-IDF export 스크립트 미실행
- PowerShell 정책 문제

조치:

```powershell
. C:\Espressif\frameworks\esp-idf-v5.5.4\export.ps1
idf.py --version
```

---

## 11.2 빌드가 shared component를 못 찾음

원인:

- 잘못된 디렉터리에서 빌드

조치:

- `embedded/occupancy-node/node` 또는 `embedded/fire-detection-node`에서 빌드

---

## 11.3 플래시는 됐는데 부팅이 반복됨

확인:

- 전원 부족
- 타겟 mismatch
- 오래된 `sdkconfig`

조치:

```powershell
idf.py fullclean
idf.py set-target esp32s3   # 또는 esp32c3
idf.py build
idf.py -p COM3 flash monitor
```

---

## 11.4 occupancy pairing이 안 됨

확인 순서:

1. gateway가 실행 중인지
2. gateway가 `home_id`를 받았는지
3. `pairing armed` 로그가 있는지
4. ESP에서 `PROVISION_AND_PAIR_REQUEST`가 나가는지
5. RPi와 ESP가 같은 AP/network 전제에 맞는지

주의:

- 현재 구조는 broadcast 의존도가 높다.
- `device_serial` mismatch면 gateway가 이벤트를 무시할 수 있다.

---

## 11.5 CSI가 안 들어옴

확인 순서:

1. initial TX가 실제 선택됐는지
2. RX에서 `CSI enabled successfully`가 보이는지
3. `data_uplink`가 `broadcast :5001` 준비됐는지
4. gateway에서 `CSI receiver on UDP 5001`가 떴는지
5. active RX가 찍히는지

추가 점검:

- AP/channel 설정
- TX/RX role mismatch
- expected transmitter MAC 불일치

---

## 11.6 firealarm이 전송되지 않음

확인 순서:

1. Wi-Fi 연결 완료 여부
2. MQTT 연결 완료 여부
3. `home_id assigned` 여부
4. 현재 이미 `s_fire_active` 상태인지

중요:

- MQTT만 붙어 있어도 `home_id`가 없으면 전송하지 않는다.

---

## 12. 운영 시 주의사항

- ESP-IDF 버전은 팀 전체 `v5.5.4`로 통일하는 것이 안전하다.
- occupancy-node 여러 대를 동시에 만질 때는 한 번에 한 보드씩 플래시하는 편이 좋다.
- pairing 순서는 곧 `esp_num` 순서이므로 현장 운영자가 순서를 실수하면 매핑이 꼬일 수 있다.
- 문서보다 실제 로그와 현재 코드 기준으로 상태를 판단해야 한다.

---

## 13. 요약

짧게 정리하면:

1. ESP-IDF 환경을 PowerShell에 먼저 로드한다.
2. occupancy는 `embedded/occupancy-node/node`, fire는 `embedded/fire-detection-node`에서 빌드한다.
3. `idf.py build`, `idf.py -p COMx flash monitor`가 기본 절차다.
4. occupancy는 부팅만 보는 것이 아니라 provisioning, pairing, initial TX, CSI uplink, TX rotation까지 확인해야 한다.
5. fire node는 센서 로그, MQTT 연결, home assignment, firealarm 발행까지 확인해야 한다.

이 문서만 따라가면 현재 repo 기준의 기본 플래시와 1차 기능 검증은 수행할 수 있다.
