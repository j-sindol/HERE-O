#!/usr/bin/env python3
"""Quick test: publish a control/system command from RPi to verify broker ACL."""
import json
import ssl
import sys
import time

import paho.mqtt.client as mqtt

BROKER = "k14a206.p.ssafy.io"
PORT = 443
PATH = "/mqtt"
HOME_ID = sys.argv[1] if len(sys.argv) > 1 else "HOME-1-0202"
CMD = sys.argv[2] if len(sys.argv) > 2 else "FIRE"

TOPIC = f"hereo/{HOME_ID}/control/system"
PAYLOAD = json.dumps({"command": "START_SCAN", "mode": CMD})

published = False


def on_connect(client, userdata, flags, reason_code, properties):
    print(f"[connected] rc={reason_code}")
    print(f"[publish]   topic={TOPIC}")
    print(f"[publish]   payload={PAYLOAD}")
    info = client.publish(TOPIC, PAYLOAD, qos=1)
    print(f"[publish]   mid={info.mid} rc={info.rc}")


def on_publish(client, userdata, mid, reason_code, properties):
    global published
    print(f"[PUBACK]    mid={mid} rc={reason_code}  ← broker confirmed delivery")
    published = True


client = mqtt.Client(
    client_id="edge-rpi-manual-test",
    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
    transport="websockets",
)
client.ws_set_options(path=PATH)
client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
client.on_connect = on_connect
client.on_publish = on_publish

client.connect(BROKER, PORT, keepalive=30)
client.loop_start()

for _ in range(50):
    time.sleep(0.1)
    if published:
        break

client.loop_stop()
client.disconnect()

if published:
    print("\n게이트웨이 로그 확인: mode -> FIRE/BASELINE_LEARNING 로그 뜨면 성공")
else:
    print("\n[WARN] PUBACK 미수신 — 브로커가 퍼블리시를 거부했거나 연결 실패")
