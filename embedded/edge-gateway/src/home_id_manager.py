import logging
import threading
from typing import Callable, Optional

logger = logging.getLogger(__name__)

HomeIdCallback = Callable[[str], None]


class HomeIdManager:
    """Manages this RPi's home_id, received via MQTT retained home-assignment message.

    The MQTT client calls on_home_assignment() when the retained message arrives.
    Callers can register a callback or poll get_home_id().
    """

    def __init__(self) -> None:
        self._home_id: Optional[str] = None
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._callback: Optional[HomeIdCallback] = None

    def set_callback(self, cb: HomeIdCallback) -> None:
        self._callback = cb

    def on_home_assignment(self, payload: dict) -> None:
        home_id = payload.get("home_id")
        if not home_id:
            logger.warning("home-assignment: missing home_id")
            return
        with self._lock:
            if self._home_id == home_id:
                return
            self._home_id = home_id
        self._event.set()
        logger.info("home_id acquired: %s", home_id)
        if self._callback:
            self._callback(home_id)

    def get_home_id(self) -> Optional[str]:
        with self._lock:
            return self._home_id

    def wait_for_home_id(self, timeout: Optional[float] = None) -> Optional[str]:
        self._event.wait(timeout=timeout)
        return self.get_home_id()
