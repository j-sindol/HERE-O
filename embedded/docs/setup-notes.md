# Embedded 개발 환경 셋업 가이드 (v1.3)

팀원 온보딩 시 이 문서의 지침을 순서대로 이행할 것.

---

## 1. 필수 환경 (반드시 통일)

| 구성 요소 | 버전 | 비고 |
|---|---|---|
| **ESP-IDF** | **v5.5.4** | 버전 상이 시 CSI 데이터 포맷 및 라이브러리 충돌 발생 |
| **Python** | 3.11+ | 설치 경로: `C:\Espressif\python_env\...` 확인 |
| **Terminal** | **PowerShell** | Git Bash 사용 금지 (환경 변수 로드 및 경로 인식 불가) |

> ESP-IDF 설치: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/get-started/windows-setup.html

---

## 2. VS Code 초기 설정 (IDF 인식 오류 해결)

`idf.py`는 ESP-IDF 설치 시 함께 제공되는 전역 CLI 도구다. 프로젝트 폴더 안에 존재하지 않으며, 환경 변수가 로드된 상태에서만 사용 가능하다.

인식되지 않을 경우 아래 설정으로 경로를 수동 할당한다.

1. **Extensions**: `Espressif IDF` 확장 프로그램 설치 확인.
2. **Settings.json 설정**:
   - `Ctrl + Shift + P` → `Open User Settings (JSON)` 선택.
   - 아래 항목을 기존 설정 끝에 추가. (경로의 역슬래시 `\\` 유지)
   ```json
   "idf.espIdfPath": "C:\\Espressif\\frameworks\\esp-idf-v5.5.4",
   "idf.toolsPath": "C:\\Espressif\\tools",
   "idf.pythonBinPath": "C:\\Espressif\\python_env\\idf5.5_py3.11_env\\Scripts\\python.exe"
   ```
3. **PowerShell 스크립트 실행 권한 해제**:
   - 시작 메뉴에서 PowerShell을 관리자 권한으로 실행.
   - 아래 명령어 입력 후 Y 선택.
   ```powershell
   Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
   ```

---

## 3. Git Clone 직후 조치 사항

### ⚠️ sdkconfig 생성 및 타겟 설정

`sdkconfig`는 `.gitignore`에 포함되어 있어 clone 직후 존재하지 않는다. 빌드 전 반드시 생성해야 한다.

**VS Code 하단 상태 표시줄 이용:**

1. **프로젝트 선택**: 하단 바의 `ESP-IDF: Select current project` 클릭 → 작업할 폴더(예: `fire-detection-node`) 선택.
2. **장치 타겟 설정**:
   - 하단 바의 `[ESP32]` 텍스트 클릭.
   - `tx`, `rx` 프로젝트 → `esp32s3` 선택.
   - `fire-detection-node` → `esp32c3` 선택.
3. **Menuconfig 실행**:
   - 하단 바의 `[톱니바퀴 아이콘]` 클릭.
   - 설정 창에서 별도 수정 없이 `[Save]` 후 닫기.
   - 프로젝트 루트에 `sdkconfig` 파일 생성 여부 확인.

### ⚠️ 보안 및 모델 파일 수동 배치
.gitignore에 등록된 파일들은 팀원이 각자 로컬 환경에 맞게 수동으로 생성/배치해야 한다.

### `secrets.h` 생성
   - 각 ESP 프로젝트의 `main/` 폴더 안에 직접 생성. 
   - 관리 항목: WiFi SSID, 비밀번호, 개인 서버(MQTT Broker) IP 등.
   - 파일 내용 예시 (`secrets.h`)
   
   ```C
      #pragma once

      /* 각자 환경에 맞게 수동으로 수정하여 사용 */
      #define WIFI_SSID "본인_와이파이_이름"
      #define WIFI_PASS "본인_와이파이_비번"
      #define MQTT_BROKER_IP "192.168.x.x" // 본인 PC 또는 서버 IP
   ```

   - **절대 Git에 Push 하지 않음.**
   
### AI 모델 배치
   - 팀 공유 드라이브에서 `.tflite/.onnx` 파일을 `edge-gateway/src/edge-inference/models/` 경로에 수동 배치.

---

## 4. 빌드 및 플래싱 (윈도우 기준)

### ESP 프로젝트 (tx / rx / fire-detection-node)

반드시 **프로젝트 루트** (`.vscode`와 `CMakeLists.txt`가 있는 폴더) 에서 실행해야 한다. `EXTRA_COMPONENT_DIRS`가 상대 경로(`../shared/components`)로 설정되어 있어 다른 경로에서 빌드하면 shared 컴포넌트를 찾지 못한다.

**방법 1: VS Code GUI (권장)**

| 아이콘 | 동작 |
|---|---|
| 망치 | Build (컴파일) |
| 콘센트 | COM 포트 선택 (장치 관리자에서 확인, 예: `COM3`) |
| 번개 | Flash (펌웨어 업로드) |
| 모니터 | Monitor (로그 확인, 탈출: `Ctrl + ]`) |

**방법 2: PowerShell 터미널**

```powershell
# 터미널 새로 열 때마다 실행 (환경 변수 로드)
. C:\Espressif\frameworks\esp-idf-v5.5.4\export.ps1

# 빌드 및 플래시
idf.py build
idf.py -p COM3 flash monitor
```

### edge-gateway (Raspberry Pi / Jetson)

리눅스 환경에서 실행.

```bash
cd embedded/edge-gateway
pip install -r requirements.txt
python src/main.py
```

---

## 5. 현재 개발 현황 (구현 필요 항목)

### ESP 프로젝트

| 항목 | 상태 |
|---|---|
| `*/main/main.c` | `app_main()` 비어 있음 |
| `*/components/*/include/*.h` | `#pragma once`만 존재, 구조체·함수 선언 필요 |
| `*/components/*/*.c` | include만 존재, 실제 로직 구현 필요 |
| `shared/components/node-config/` | UDP 포트, MQTT 주소 등 공통 설정 정의 필요 |
| `rx/main/main.c` | WiFi CSI 인터럽트 핸들러 등록 및 데이터 시리얼라이즈 로직 미구현 |
| `*/test/` | ESP-IDF Unity 기반 테스트 미작성 |

### edge-gateway

| 항목 | 상태 |
|---|---|
| `requirements.txt` | 미생성 |
| `src/main.py` | 미생성 |
| `src/` 하위 전체 `.py` | 미생성 |
| MQTT 수신 → AI 추론 → 웹 전송 로직 | 미작성 |

### shared/protocol/

| 항목 | 상태 |
|---|---|
| UDP 패킷 포맷 명세 | 미작성 |
| MQTT 토픽 구조 명세 | 미작성 |

---

## 6. 주의사항 및 에러 대응

- **민감 정보 유출 방지**: shared/ 컴포넌트에는 공통 규격(포트, 토픽 등)만 적고, 개인 IP나 비번은 반드시 main/secrets.h에서 관리할 것.
- **포트 인식 불능**: 장치 관리자 → 포트(COM & LPT) 확인. 드라이버 미설치 시 CP210x 또는 CH340 드라이버 설치.
- **빌드 클린**: 원인 불명의 빌드 에러 발생 시 `[쓰레기통 아이콘 (Full Clean)]` 후 재빌드.
- **shared/ 코드 수정 시 공지 필수**: `shared/` 폴더 수정은 tx/rx 양쪽 빌드에 즉각 영향을 미치므로 수정 전 단톡방에 반드시 공지.
- **tx/rx 동시 플래시 주의**: 같은 WiFi 채널에서 여러 보드를 플래시할 때 충돌 가능. 한 번에 하나씩 진행.
- **ESP-IDF 버전 반드시 통일**: v5.0과 v5.2 간에도 CSI API 차이 존재. 팀 전체 v5.5.4 고정.
