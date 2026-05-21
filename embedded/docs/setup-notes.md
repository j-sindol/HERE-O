# Embedded 개발 환경 셋업 가이드 (v1.3)

팀원 온보딩 시 이 문서 기준 순차 이행.
대상 범위: `embedded/edge-gateway`, `embedded/occupancy-node`, `embedded/fire-detection-node`.

---

## 1. 필수 환경 (반드시 통일)

| 구성 요소 | 버전 | 비고 |
|---|---|---|
| ESP-IDF | v5.5.4 | 버전 상이 시 CSI 포맷/API 충돌 가능성 |
| Python | 3.11+ | ESP-IDF Python 경로 확인 필요 |
| Terminal | PowerShell | Git Bash 사용 지양 |
| VS Code + Espressif IDF Extension | 최신 | IDF 플러그인 필수 |
| Git | 최신 | 저장소 동기화 용도 |

ESP-IDF 설치 문서: https://docs.espressif.com/projects/esp-idf/en/stable/esp32/get-started/windows-setup.html

---

## 2. VS Code 초기 설정 (IDF 인식 오류 대응)

`idf.py`는 전역 도구이므로 환경 변수 로드 상태 필요.
인식 실패 시 아래 경로 수동 설정.

```json
"idf.espIdfPath": "C:\\Espressif\\frameworks\\esp-idf-v5.5.4",
"idf.toolsPath": "C:\\Espressif\\tools",
"idf.pythonBinPath": "C:\\Espressif\\python_env\\idf5.5_py3.11_env\\Scripts\\python.exe"
```

PowerShell 실행 정책 설정.

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

---

## 3. 저장소 준비

```bash
git clone <repo-url>
cd S14P31A206
```

---

## 4. Clone 직후 필수 조치

### 4.1 sdkconfig 생성 및 타겟 설정

`sdkconfig`는 커밋 제외 파일이므로 각자 생성 필요.

1. VS Code 하단 `ESP-IDF: Select current project`에서 프로젝트 선택
2. Target 설정
- `occupancy-node`: `esp32s3`
- `fire-detection-node`: `esp32c3`
3. Menuconfig 열기 후 저장
4. 프로젝트 루트에 `sdkconfig` 생성 확인

### 4.2 `secrets.h` 생성

각 ESP 프로젝트 `main/` 아래 `secrets.h` 수동 생성.

```c
#pragma once
#define WIFI_SSID "본인_와이파이"
#define WIFI_PASS "본인_비밀번호"
#define MQTT_BROKER_IP "192.168.x.x"
```

민감정보 커밋 금지.

### 4.3 AI 모델 파일 수동 배치

팀 공유 저장소의 `.tflite/.onnx` 파일을 아래 경로에 배치.
- `embedded/edge-gateway/src/edge-inference/models/`

---

## 5. 빌드 및 플래싱 (Windows 기준)

### 5.1 ESP 프로젝트 (`tx` / `rx` / `fire-detection-node`)

반드시 각 프로젝트 루트에서 실행.

```powershell
. C:\Espressif\frameworks\esp-idf-v5.5.4\export.ps1
idf.py build
idf.py -p COM3 flash monitor
```

VS Code GUI 사용 시.

| 아이콘 | 동작 |
|---|---|
| 망치 | Build |
| 콘센트 | COM 포트 선택 |
| 번개 | Flash |
| 모니터 | Monitor |

### 5.2 Edge Gateway 준비/실행

```bash
cd embedded/edge-gateway
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
python src/main.py
```

---

## 6. 기본 동작 점검

- Gateway 로그에서 node discovery 수신 확인
- Occupancy RX에서 CSI 업링크 전송 확인
- Fire Node 이벤트 전송/수신 확인
- Backend MQTT 연동 확인

---

## 7. 현재 개발 현황 (누락 방지 체크)

### 7.1 ESP 영역

| 항목 | 상태 |
|---|---|
| `*/main/main.c` | 프로젝트별 구현 상태 상이, 최신 브랜치 기준 점검 필요 |
| `*/components/*` | 컴포넌트별 구현 편차 존재, 기능별 확인 필요 |
| `shared/components/node-config/` | 공통 설정 영향 범위 큼, 수정 시 공지 필요 |
| `*/test/` | 보드 통합 테스트 추가 여지 |

### 7.2 Edge Gateway 영역

| 항목 | 상태 |
|---|---|
| `requirements.txt` | 존재 |
| `src/main.py` | 존재 |
| `src/` 하위 모듈 | 존재 |
| MQTT 수신/업링크 | 구현 존재, 운영 환경 검증 필요 |

### 7.3 Protocol 문서 영역

| 항목 | 상태 |
|---|---|
| UDP 패킷 포맷 | `docs/protocols/device-device-spec.md` 참조 |
| MQTT 토픽 구조 | `docs/protocols/device-server-spec.md` 참조 |

---

## 8. 트러블슈팅 체크리스트

- 포트 인식 실패: 장치 관리자/드라이버 확인
- 빌드 실패: IDF 버전/target/sdkconfig 재확인
- Gateway 미수신: `wlan0` AP 연결 상태 확인
- MQTT 미전송: `.env` 브로커 주소/계정 확인
- 불명확 빌드 에러: Full Clean 후 재시도

---

## 9. 주의사항

- 민감정보(`secrets.h`, 계정정보) 커밋 금지
- `shared/` 수정 시 tx/rx 전체 영향 공지 필수
- 다중 보드 플래시 동시 진행 지양
- 팀 전체 ESP-IDF 버전 통일 유지
