# edge-gateway

라즈베리파이에서 동작하는 edge gateway 코드입니다.

## 실행

```bash
pip install -r requirements.txt
python src/main.py
```

## 디렉터리 구조

```text
src/
  main.py
    실행 진입점. 실제 앱 로직은 `app/main.py`를 호출합니다.

  app/
    게이트웨이 부팅, 모드 전환, 주기 작업 실행 같은 전체 흐름을 담당합니다.

  core/
    공통 설정, 상태 관리, 로컬 저장소 관련 코드를 둡니다.
    - config.py
    - state.py
    - store.py

  nodes/
    ESP 노드 탐색과 역할 제어 관련 코드를 둡니다.
    - node_discovery.py
    - node_registry.py
    - node_tracker.py
    - role_controller.py

  pipeline/
    CSI 수신과 추론 처리 코드를 둡니다.
    - csi_receiver.py
    - inference.py

  uplink/
    서버 통신 관련 코드를 둡니다.
    - mqtt_client.py
    - ws_uploader.py
```

## 현재 정리 기준

- `dev`의 기존 실행 흐름은 최대한 유지합니다.
- 이번 브랜치에서 필요했던 기능 중 실제로 쓰이는 것만 남겼습니다.
- 비어 있던 placeholder 폴더와 사용하지 않는 보조 파일은 제거했습니다.
