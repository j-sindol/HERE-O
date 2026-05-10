import asyncio
import logging
import os

from app.collection_ui import CollectionEventLogger, CollectionUiServer
from core.state import State
from nodes.node_registry import NodeRegistry, NodeRole
from nodes.node_tracker import NodeTracker


def _build_preview_logger() -> CollectionEventLogger:
    state = State()
    state.set_home_id(os.getenv("COLLECTION_UI_PREVIEW_HOME_ID", "LOCAL-PREVIEW"))

    registry = NodeRegistry()
    tracker = NodeTracker()

    if os.getenv("COLLECTION_UI_PREVIEW_SAMPLE_NODES", "true").lower() == "true":
        registry.register("192.168.0.21", "AA:BB:CC:DD:EE:01", NodeRole.TX)
        registry.assign_esp_num("AA:BB:CC:DD:EE:01", 0)
        registry.register("192.168.0.22", "AA:BB:CC:DD:EE:02", NodeRole.RX)
        registry.assign_esp_num("AA:BB:CC:DD:EE:02", 1)
        registry.register("192.168.0.23", "AA:BB:CC:DD:EE:03", NodeRole.RX)
        registry.assign_esp_num("AA:BB:CC:DD:EE:03", 2)
        tracker.update(1)
        tracker.update(2)

    return CollectionEventLogger(state, registry, tracker)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logger = _build_preview_logger()
    asyncio.run(CollectionUiServer(logger).run())


if __name__ == "__main__":
    main()
