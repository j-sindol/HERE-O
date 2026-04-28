import asyncio
import json
import logging
import socket
from datetime import datetime, timezone

from config import (
    CTRL_BROADCAST,
    CTRL_UDP_PORT,
    SWITCH_GUARD_MS,
    SWITCH_INTERVAL_MS,
    SWITCH_PACKET_COUNT,
)

log = logging.getLogger(__name__)

_SLOT_SECS = (SWITCH_PACKET_COUNT * SWITCH_INTERVAL_MS + SWITCH_GUARD_MS) / 1000


def _ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


class SwitchController:
    def __init__(self):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    def _send(self, payload: dict):
        self._sock.sendto(json.dumps(payload).encode(), (CTRL_BROADCAST, CTRL_UDP_PORT))

    async def run_cycle(self, node_ids: list[int]):
        """모든 노드를 순서대로 Tx로 지정하는 한 사이클을 수행한다."""
        if len(node_ids) < 2:
            await asyncio.sleep(1.0)
            return
        for tx in node_ids:
            self._send({
                "cmd":            "SWITCH_ROLE",
                "current_tx":     tx,
                "current_rx":     [n for n in node_ids if n != tx],
                "packet_count":   SWITCH_PACKET_COUNT,
                "interval_ms":    SWITCH_INTERVAL_MS,
                "guard_time_ms":  SWITCH_GUARD_MS,
                "server_time_ms": _ms(),
            })
            await asyncio.sleep(_SLOT_SECS)

    def stop_all(self, node_ids: list[int]):
        if not node_ids:
            return
        self._send({
            "cmd":            "STOP",
            "current_tx":     node_ids[0],
            "current_rx":     node_ids[1:],
            "packet_count":   0,
            "interval_ms":    0,
            "guard_time_ms":  0,
            "server_time_ms": _ms(),
        })

    def close(self):
        self._sock.close()
