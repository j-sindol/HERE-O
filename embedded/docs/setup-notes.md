# Embedded 개발 환경 셋업 노트

팀원 온보딩 시 반드시 확인해야 할 사항들을 정리한 문서.

---

## 1. 개발 환경 요구사항

| 구성 요소 | 버전 | 비고 |
|---|---|---|
| ESP-IDF | v5.x | 버전 통일 필요 — 팀 내 동일 버전 사용 권장 |
| Python | 3.11+ | ESP-IDF 내부 툴체인 및 edge-gateway |
| CMake | 3.16+ | ESP-IDF 설치 시 자동 포함 |

> ESP-IDF 설치: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/get-started/

---

## 2. .gitignore 관련 — 반드시 읽을 것

### sdkconfig가 커밋되지 않는다

`sdkconfig` 파일은 `.gitignore`에 포함되어 있다. clone 직후 빌드하면 에러가 난다.

**각 프로젝트 디렉토리에서 최초 1회 실행 필요:**
```bash
# tx
cd embedded/occupancy-node/tx
idf.py set-target esp32s3
idf.py menuconfig   # 저장 후 종료

# rx
cd embedded/occupancy-node/rx
idf.py set-target esp32s3
idf.py menuconfig

# fire-detection-node
cd embedded/fire-detection-node
idf.py set-target esp32c3
idf.py menuconfig
```

### build/ 디렉토리가 커밋되지 않는다

빌드 산출물 전체(`build/`, `*.bin`, `*.elf`, `*.map` 등)는 gitignore 처리되어 있다. 매번 로컬에서 빌드해야 한다.

### secrets.h / secrets.py는 커밋하지 않는다

WiFi SSID, 서버 IP 등 민감 정보는 `secrets.h` (ESP) 또는 `secrets.py` (RPi)로 분리하고 gitignore에 포함되어 있다. 각자 로컬에 생성해서 사용한다.

### AI 모델 파일은 커밋되지 않는다

`edge-gateway/src/edge-inference/models/` 안의 `.pt`, `.onnx`, `.tflite`, `.h5` 파일은 모두 gitignore 처리되어 있다. 모델 파일은 별도 경로(S3 또는 팀 공유 드라이브)에서 받아서 로컬에 배치한다.

---

## 3. 빌드 방법

### ESP 프로젝트 (tx / rx / fire-detection-node)

반드시 **각 프로젝트 루트 디렉토리**에서 실행해야 한다.

```bash
# 예: tx 빌드
cd embedded/occupancy-node/tx
idf.py build

# 플래시
idf.py -p /dev/ttyUSB0 flash monitor
```

> `EXTRA_COMPONENT_DIRS`가 상대 경로(`../shared/components`)로 설정되어 있어서, tx/rx 루트가 아닌 다른 경로에서 빌드하면 shared 컴포넌트를 찾지 못한다.

### edge-gateway (Raspberry Pi)

```bash
cd embedded/edge-gateway
pip install -r requirements.txt   # requirements.txt 작성 후 사용
python src/main.py
```

---

## 4. 미완성 / 개발 필요 항목

아래 항목들은 폴더·파일 구조만 잡혀 있고 실제 구현이 없다.

### ESP 프로젝트
| 파일 | 상태 | 내용 |
|---|---|---|
| `*/main/main.c` | 뼈대만 존재 | `app_main()` 비어 있음 |
| `*/components/*/include/*.h` | `#pragma once`만 존재 | 구조체·함수 선언 필요 |
| `*/components/*/*.c` | include만 존재 | 실제 로직 구현 필요 |
| `shared/components/node-config/` | 뼈대만 존재 | WiFi SSID, 서버 IP 등 공통 설정 정의 필요 |
| `*/test/` | 빈 폴더 | ESP-IDF Unity 기반 테스트 미작성 |

### edge-gateway (Raspberry Pi)
| 항목 | 상태 |
|---|---|
| `requirements.txt` | 미생성 |
| `src/main.py` | 미생성 |
| `src/` 하위 모든 `.py` 파일 | 미생성 |

### shared/protocol/
| 항목 | 상태 |
|---|---|
| UDP 패킷 포맷 명세 | 미작성 |
| MQTT 토픽 구조 명세 | 미작성 |

---

## 5. 주의사항

- **ESP-IDF 버전 반드시 통일**: v5.0과 v5.2 간에도 CSI API 차이가 있으므로 팀 전체 동일 버전 사용.
- **컴포넌트명 하이픈 포함**: `signal-transmitter`, `csi-measurement` 등 하이픈이 포함된 컴포넌트명은 ESP-IDF v5.x에서 지원하나, 일부 구버전 툴과 IDE에서 인식 못 할 수 있음.
- **tx/rx 동시 플래시 주의**: 같은 WiFi 채널에서 여러 보드를 플래시할 때 충돌 가능. 한 번에 하나씩 진행.
