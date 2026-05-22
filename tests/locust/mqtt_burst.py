"""
MQTT 부하 테스트 — 화재 발생 시나리오 시뮬레이션
=================================================

목적:
  실제 화재 시나리오를 재현한다.
  화재 발생 시 해당 빌딩의 모든 RPi가 500ms마다 occupancy를 전송한다.
  빌딩 수를 단계별로 늘려 서버 한계점을 측정한다.

테스트 설계:
  Stage 1: 빌딩 1개 화재  → 홈  90개 동시 발송
  Stage 2: 빌딩 2개 동시  → 홈 180개 동시 발송
  Stage 3: 빌딩 3개 동시  → 홈 270개 동시 발송
  Stage 4: 빌딩 4개 동시  → 홈 360개 동시 발송
  Stage 5: 빌딩 5개 동시  → 홈 450개 동시 발송

측정 지표:
  - MQTT publish 성공률 (Locust 기본 제공)
  - publish 지연시간 (PUBACK 왕복)
  - 어느 Stage에서 처음 에러/지연 발생하는지

사전 조건:
  - 각 테스트 빌딩에 ACTIVE incident 생성 필요 (setup_incidents.sh 참고)
  - pip install locust paho-mqtt
  - IoT Core 인증서 파일 필요:
      docs-private/infra/iot-certs/rpi-cert.pem
      docs-private/infra/iot-certs/rpi-private.key
      docs-private/infra/iot-certs/AmazonRootCA1.pem

실행 예시 (AWS IoT Core):
  # 인증서 경로 설정 후 실행
  export IOT_CERT=docs-private/infra/iot-certs/rpi-cert.pem
  export IOT_KEY=docs-private/infra/iot-certs/rpi-private.key
  export IOT_CA=docs-private/infra/iot-certs/AmazonRootCA1.pem

  # Stage 1 (빌딩 1개, 90홈):
  locust -f mqtt_burst.py --headless -u 90 -r 9 --run-time 5m --env STAGE=1

  # Stage 3 (빌딩 3개, 270홈):
  locust -f mqtt_burst.py --headless -u 270 -r 27 --run-time 5m --env STAGE=3

  # 전체 단계 자동 실행:
  bash run_mqtt_stages.sh

환경변수:
  MQTT_HOST   : a14n09t84eu1u3-ats.iot.ap-northeast-2.amazonaws.com (기본값)
  MQTT_PORT   : 8883 (기본값, MQTT over TLS)
  IOT_CERT    : IoT Core 클라이언트 인증서 경로
  IOT_KEY     : IoT Core 프라이빗 키 경로
  IOT_CA      : Amazon Root CA 경로
  STAGE       : 1~5 (기본값 1, 몇 개 빌딩 활성화할지)
  MSG_INTERVAL: 0.5 초 (기본값, 500ms)
"""
import os
import json
import time
import random
import threading
from datetime import datetime, timezone
from itertools import islice

import paho.mqtt.client as mqtt
from locust import User, task, events

# ─── 설정 ────────────────────────────────────────────────────────────────────
MQTT_HOST    = os.getenv('MQTT_HOST', 'a14n09t84eu1u3-ats.iot.ap-northeast-2.amazonaws.com')
MQTT_PORT    = int(os.getenv('MQTT_PORT', 8883))
MSG_INTERVAL = float(os.getenv('MSG_INTERVAL', 0.5))
STAGE        = int(os.getenv('STAGE', 1))  # 활성화할 빌딩 수 (1~5)

# IoT Core 인증서 경로
IOT_CERT = os.getenv('IOT_CERT', 'docs-private/infra/iot-certs/rpi-cert.pem')
IOT_KEY  = os.getenv('IOT_KEY',  'docs-private/infra/iot-certs/rpi-private.key')
IOT_CA   = os.getenv('IOT_CA',   'docs-private/infra/iot-certs/AmazonRootCA1.pem')

# ─── 빌딩별 홈 목록 (DB에서 추출, 각 90개) ────────────────────────────────────
# building_id → homeId 목록 매핑
BUILDINGS = {
    62: [
        f"B62F{f}H{h}"
        for f in list(range(1,10)) + list(range(10,16))
        for h in range(1, 7)
    ],
    70: [
        f"B70F{f}H{h}"
        for f in list(range(1,10)) + list(range(10,16))
        for h in range(1, 7)
    ],
    86: [
        f"B86F{f}H{h}"
        for f in list(range(1,10)) + list(range(10,16))
        for h in range(1, 7)
    ],
    102: [
        f"B102F{f}H{h}"
        for f in list(range(1,10)) + list(range(10,16))
        for h in range(1, 7)
    ],
    118: [
        f"B118F{f}H{h}"
        for f in list(range(1,10)) + list(range(10,16))
        for h in range(1, 7)
    ],
}

# STAGE에 따라 활성화할 빌딩 선택
_ACTIVE_BUILDING_IDS = list(BUILDINGS.keys())[:STAGE]
HOME_IDS = [
    home_id
    for bld_id in _ACTIVE_BUILDING_IDS
    for home_id in BUILDINGS[bld_id]
]

print(f"[MQTT Test] Stage {STAGE}: 빌딩 {STAGE}개, 홈 {len(HOME_IDS)}개 활성화")
print(f"[MQTT Test] 활성 빌딩: {_ACTIVE_BUILDING_IDS}")


def _make_occupancy_payload(home_id: str) -> str:
    """
    OccupancyHandler.OccupancyPayload 형식에 맞는 메시지 생성
    - homeId: MQTT 토픽과 일치해야 함
    - personCount: 0~4 랜덤
    - status: 실제 화재 상황 가중치 반영
    - locationZone: personCount 수만큼 좌표 생성
    - aliveNode: 7개 ESP 노드 (seed 데이터 기준)
    - timestamp: UTC ISO 8601
    """
    person_count = random.randint(0, 4)
    # MQTT ObjectMapper는 SNAKE_CASE — snake_case 필드명 필수
    return json.dumps({
        "home_id": home_id,
        "person_count": person_count,
        "status": random.choices(
            ["STABLE", "WEAK", "NONE", "UNKNOWN"],
            weights=[60, 20, 15, 5]
        )[0],
        "location_zone": [
            {
                "x": round(random.uniform(0.5, 9.5), 2),
                "y": round(random.uniform(0.5, 9.5), 2),
            }
            for _ in range(person_count)
        ],
        "alive_node": [1, 2, 3, 4, 5, 6, 7],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


class MqttFireUser(User):
    """
    화재 발생 RPi를 시뮬레이션하는 Locust User.
    각 VU = 하나의 홈(RPi)
    연결 후 500ms마다 occupancy 메시지 발행.
    """
    # Locust가 VU를 할당하는 순서대로 homeId 배정
    _home_index = 0
    _lock = threading.Lock()

    def on_start(self):
        with MqttFireUser._lock:
            idx = MqttFireUser._home_index % len(HOME_IDS)
            MqttFireUser._home_index += 1
        self.home_id = HOME_IDS[idx]
        self.client_id = f"lt-rpi-{self.home_id}"
        self.topic = f"hereo/{self.home_id}/event/occupancy"

        self._client = mqtt.Client(client_id=self.client_id)
        self._client.tls_set(
            ca_certs=IOT_CA,
            certfile=IOT_CERT,
            keyfile=IOT_KEY,
        )

        self._connected = threading.Event()
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect

        start = time.time()
        self._client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=60)
        self._client.loop_start()

        if not self._connected.wait(timeout=15):
            events.request.fire(
                request_type='MQTT',
                name='connect',
                response_time=int((time.time() - start) * 1000),
                response_length=0,
                exception=Exception("Connection timeout"),
            )

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self._connected.set()

    def _on_disconnect(self, client, userdata, rc):
        self._connected.clear()

    def on_stop(self):
        # disconnect() 를 loop_stop() 보다 먼저 호출해야 DISCONNECT 패킷이 Mosquitto에 전달됨.
        # 반대 순서면 네트워크 스레드가 먼저 중단되어 패킷 미전달 →
        # Mosquitto keepalive 60초 만료 대기 → 순차 테스트 시 연결 누적 → fd 한계 초과
        self._client.disconnect()
        self._client.loop_stop()

    @task
    def publish_occupancy(self):
        """500ms마다 occupancy 발행 — 화재 시 RPi 동작 재현"""
        if not self._connected.is_set():
            return

        payload = _make_occupancy_payload(self.home_id)
        t_start = time.time()

        info = self._client.publish(
            self.topic,
            payload,
            qos=0,  # 화재 시 occupancy는 QoS 0 (서비스 스펙)
        )

        elapsed_ms = int((time.time() - t_start) * 1000)
        success = info.rc == mqtt.MQTT_ERR_SUCCESS

        events.request.fire(
            request_type='MQTT QoS0',
            name=f'occupancy (stage={STAGE})',
            response_time=elapsed_ms,
            response_length=len(payload),
            exception=None if success else Exception(f"publish rc={info.rc}"),
        )

        time.sleep(MSG_INTERVAL)
