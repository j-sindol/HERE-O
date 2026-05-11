"""
시나리오 4: MQTT 버스트 부하 테스트
여러 집(homeId)에서 동시에 occupancy 메시지를 발행하여 Backend MQTT 처리 한계를 측정.

실행:
  pip install locust paho-mqtt
  locust -f mqtt_burst.py --headless -u 100 -r 10 --run-time 5m --host wss://k14a206.p.ssafy.io

환경 변수:
  MQTT_HOST   : k14a206.p.ssafy.io (기본값)
  MQTT_PORT   : 443 (기본값, wss)
  MSG_INTERVAL: 1.0 초 (기본값, 집당 메시지 발행 간격)
"""
import os
import json
import time
import random
import threading
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from locust import User, task, between, events

MQTT_HOST    = os.getenv('MQTT_HOST', 'k14a206.p.ssafy.io')
MQTT_PORT    = int(os.getenv('MQTT_PORT', 443))
MSG_INTERVAL = float(os.getenv('MSG_INTERVAL', 1.0))

# 테스트용 homeId 풀 (실제 존재하는 homeId로 변경 필요)
HOME_IDS = [f'home-{str(i).zfill(3)}' for i in range(1, 201)]


def make_occupancy_payload(home_id: str) -> str:
    person_count = random.randint(0, 5)
    return json.dumps({
        'homeId': home_id,
        'personCount': person_count,
        'status': 'NORMAL',
        'locationZone': [
            {'x': round(random.uniform(0, 10), 2), 'y': round(random.uniform(0, 10), 2)}
            for _ in range(person_count)
        ],
        'aliveNode': random.sample(range(1, 6), min(3, 5)),
        'timestamp': datetime.now(timezone.utc).isoformat(),
    })


class MqttUser(User):
    """
    Locust User — 각 VU가 MQTT 클라이언트 1개를 유지하고
    할당된 homeId로 주기적으로 occupancy 메시지 발행
    """
    wait_time = between(MSG_INTERVAL * 0.8, MSG_INTERVAL * 1.2)

    def on_start(self):
        self.home_id = random.choice(HOME_IDS)
        self.client_id = f'locust-{self.home_id}-{int(time.time())}'

        self._client = mqtt.Client(
            client_id=self.client_id,
            transport='websockets',
        )
        self._client.tls_set()
        self._client.ws_set_options(path='/mqtt')

        self._connected = threading.Event()
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect

        self._client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=30)
        self._client.loop_start()
        self._connected.wait(timeout=10)

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            self._connected.set()

    def _on_disconnect(self, client, userdata, rc):
        self._connected.clear()

    def on_stop(self):
        self._client.loop_stop()
        self._client.disconnect()

    @task
    def publish_occupancy(self):
        if not self._connected.is_set():
            return

        topic   = f'hereo/{self.home_id}/event/occupancy'
        payload = make_occupancy_payload(self.home_id)
        t_start = time.time()

        info = self._client.publish(topic, payload, qos=0)
        info.wait_for_publish(timeout=2.0)

        elapsed_ms = int((time.time() - t_start) * 1000)
        success    = info.rc == mqtt.MQTT_ERR_SUCCESS

        events.request.fire(
            request_type = 'MQTT',
            name         = 'occupancy publish',
            response_time= elapsed_ms,
            response_length = len(payload),
            exception    = None if success else Exception(f'rc={info.rc}'),
        )
