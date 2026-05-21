# Embedded 온보딩 매뉴얼

신규 팀원 임베디드 개발 환경 셋업 문서.
대상 범위: `embedded/edge-gateway`, `embedded/occupancy-node`, `embedded/fire-detection-node`.

## 1. 사전 준비

| 항목 | 권장 버전 |
|---|---|
| ESP-IDF | v5.5.x |
| Python | 3.11+ |
| VS Code + Espressif IDF Extension | 최신 |
| Git | 최신 |

## 2. 저장소 준비

```bash
git clone <repo-url>
cd S14P31A206
```

## 3. Occupancy / Fire 노드 준비

1. VS Code에서 해당 프로젝트 폴더 열기
2. IDF Target 설정
- `occupancy-node`: `esp32s3`
- `fire-detection-node`: `esp32c3`
3. `idf.py build` 실행
4. 보드 연결 후 `idf.py -p <PORT> flash monitor` 실행

## 4. Edge Gateway 준비

```bash
cd embedded/edge-gateway
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
python src/main.py
```

## 5. 기본 동작 점검

- Gateway 로그에서 노드 discovery 수신 확인
- Occupancy RX에서 CSI 업링크 패킷 송신 확인
- Fire Node 이벤트 전송 시 Gateway 수신 확인
- Backend MQTT 연동 상태 확인

## 6. 트러블슈팅 체크리스트

- 포트 인식 실패: 드라이버/포트 번호 재확인
- 빌드 실패: IDF 버전 및 target 재확인
- Gateway 미수신: `wlan0` AP 연결 상태 확인
- MQTT 미전송: `.env` 브로커 주소/계정 확인

## 7. 담당자

| 이름 | 담당 |
|---|---|
| 박수민 | Embedded 총괄, Gateway |
| 장유진 | Embedded/OCR Fusion 일부 |
| 이준영 | AI/Embedded 연계 |
| 이경민 | 초기 테스트 |
