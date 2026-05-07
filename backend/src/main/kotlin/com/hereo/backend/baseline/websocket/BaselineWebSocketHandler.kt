package com.hereo.backend.baseline.websocket

import com.fasterxml.jackson.databind.ObjectMapper
import com.hereo.backend.baseline.messaging.BaselineComputeMessage
import com.hereo.backend.baseline.messaging.BaselineComputeProducer
import com.hereo.backend.repository.HomeRepository
import org.bson.Document
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.data.mongodb.core.MongoTemplate
import org.springframework.stereotype.Component
import org.springframework.web.socket.CloseStatus
import org.springframework.web.socket.TextMessage
import org.springframework.web.socket.WebSocketSession
import org.springframework.web.socket.handler.TextWebSocketHandler
import java.time.OffsetDateTime
import java.time.ZoneOffset
import java.util.UUID

@Component
class BaselineWebSocketHandler(
    private val homeRepository: HomeRepository,
    private val mongoTemplate: MongoTemplate,
    private val baselineComputeProducer: BaselineComputeProducer,
    private val baselineSessionRegistry: BaselineSessionRegistry,
    @Qualifier("rabbitObjectMapper") private val objectMapper: ObjectMapper,
) : TextWebSocketHandler() {

    private val log = LoggerFactory.getLogger(BaselineWebSocketHandler::class.java)

    override fun afterConnectionEstablished(session: WebSocketSession) {
        val homeId = extractHomeId(session) ?: run {
            session.close(CloseStatus.BAD_DATA.withReason("homeId missing"))
            return
        }
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
        if (home == null) {
            session.close(CloseStatus(4404, "home not found"))
            return
        }
        if (baselineSessionRegistry.has(homeId)) {
            session.close(CloseStatus(4409, "active session exists"))
            return
        }
        session.attributes[ATTR_HOME_ID] = homeId
        log.info("baseline ws connected: homeId={}, sessionUri={}", homeId, session.uri)
    }

    override fun handleTextMessage(session: WebSocketSession, message: TextMessage) {
        val homeId = session.attributes[ATTR_HOME_ID] as? String ?: return
        val node = runCatching { objectMapper.readTree(message.payload) }.getOrNull()
        val type = node?.get("type")?.asText()
        when (type) {
            "session_start" -> handleSessionStart(session, homeId, node)
            "csi_frame" -> handleCsiFrame(session, homeId, node)
            "session_end" -> handleSessionEnd(session, homeId, node)
            else -> {
                log.warn("baseline ws: unknown message type: type={}, homeId={}", type, homeId)
                sendError(session, null, "INVALID_MESSAGE", "unknown message type: $type")
            }
        }
    }

    override fun afterConnectionClosed(session: WebSocketSession, status: CloseStatus) {
        val homeId = session.attributes[ATTR_HOME_ID] as? String ?: return
        val active = baselineSessionRegistry.unregister(homeId)
        if (active != null) {
            log.warn(
                "baseline ws closed without session_end: homeId={}, sessionId={}, status={}",
                homeId, active.sessionId, status,
            )
        }
    }

    private fun handleSessionStart(session: WebSocketSession, homeId: String, node: com.fasterxml.jackson.databind.JsonNode) {
        val sessionId = UUID.randomUUID()
        val startedAt = OffsetDateTime.now(ZoneOffset.UTC)
        if (!baselineSessionRegistry.tryRegister(homeId, sessionId, startedAt)) {
            sendError(session, sessionId.toString(), "ACTIVE_SESSION_EXISTS", "session already in progress")
            session.close(CloseStatus(4409, "active session exists"))
            return
        }
        val state = baselineSessionRegistry.get(homeId)!!
        state.nNodes = node.get("n_nodes")?.asInt() ?: 0
        state.nAntennas = node.get("n_antennas")?.asInt() ?: 0
        state.nSubcarriers = node.get("n_subcarriers")?.asInt() ?: 0
        state.expectedFrames = node.get("expected_frames")?.asInt() ?: 0

        val ack = mapOf(
            "type" to "session_ack",
            "session_id" to sessionId.toString(),
            "home_id" to homeId,
            "accepted_at" to OffsetDateTime.now(ZoneOffset.UTC).toString(),
        )
        session.sendMessage(TextMessage(objectMapper.writeValueAsString(ack)))
        log.info("baseline session started: homeId={}, sessionId={}", homeId, sessionId)
    }

    private fun handleCsiFrame(session: WebSocketSession, homeId: String, node: com.fasterxml.jackson.databind.JsonNode) {
        val state = baselineSessionRegistry.get(homeId) ?: run {
            sendError(session, null, "NO_ACTIVE_SESSION", "session_start not received")
            return
        }
        val frame = mutableMapOf<String, Any?>(
            "esp_num" to node.get("esp_num")?.asInt(),
            "sequence" to node.get("sequence")?.asInt(),
            "freq_mhz" to node.get("freq_mhz")?.asInt(),
            "rssi" to node.get("rssi")?.asInt(),
            "noise_floor" to node.get("noise_floor")?.asInt(),
            "iq" to objectMapper.convertValue(node.get("iq"), List::class.java),
            "timestamp" to node.get("timestamp")?.asText(),
        )
        state.frames.add(frame)
    }

    private fun handleSessionEnd(session: WebSocketSession, homeId: String, node: com.fasterxml.jackson.databind.JsonNode) {
        val state = baselineSessionRegistry.unregister(homeId) ?: run {
            sendError(session, null, "NO_ACTIVE_SESSION", "session_start not received")
            return
        }
        val totalFramesSent = node.get("total_frames_sent")?.asInt() ?: state.frames.size
        val endedAt = OffsetDateTime.now(ZoneOffset.UTC)

        val doc = Document().apply {
            put("session_id", state.sessionId.toString())
            put("home_id", state.homeId)
            put("started_at", state.startedAt.toString())
            put("ended_at", endedAt.toString())
            put("n_nodes", state.nNodes)
            put("n_antennas", state.nAntennas)
            put("n_subcarriers", state.nSubcarriers)
            put("expected_frames", state.expectedFrames)
            put("total_frames_sent", totalFramesSent)
            put("received_frames", state.frames.size)
            put("frames", state.frames)
        }
        // TODO(perf): 12,000 frames 동기 insert가 WS 핸들러 스레드를 블로킹. 부하 시 @Async 또는 chunk 단위 저장 검토
        val mongoDocId = runCatching { mongoTemplate.insert(doc, RAW_CSI_COLLECTION) }
            .map { it.getObjectId("_id").toHexString() }
            .onFailure {
                log.error(
                    "baseline raw_csi mongo save failed: homeId={}, sessionId={}",
                    homeId, state.sessionId, it,
                )
                sendError(session, state.sessionId.toString(), "SAVE_FAILED", "raw csi persist failed")
                runCatching { session.close(CloseStatus.SERVER_ERROR) }
            }
            .getOrNull() ?: return

        runCatching {
            baselineComputeProducer.publish(
                BaselineComputeMessage(
                    sessionId = state.sessionId,
                    homeId = state.homeId,
                    rawCsiMongoDocId = mongoDocId,
                    nFrames = state.frames.size,
                    nNodes = state.nNodes,
                    nSubcarriers = state.nSubcarriers,
                    requestedAt = endedAt,
                )
            )
        }.onFailure {
            // mongo는 저장됐지만 GPU 계산 요청 미전달 → EPIC 6 컨슈머가 작업 보강 시 재처리
            log.error(
                "baseline.compute publish failed: homeId={}, sessionId={}, mongoDocId={}",
                homeId, state.sessionId, mongoDocId, it,
            )
            sendError(session, state.sessionId.toString(), "PUBLISH_FAILED", "baseline compute enqueue failed")
            runCatching { session.close(CloseStatus.SERVER_ERROR) }
            return
        }
        log.info(
            "baseline session ended: homeId={}, sessionId={}, frames={}, mongoDocId={}",
            homeId, state.sessionId, state.frames.size, mongoDocId,
        )

        val closed = mapOf(
            "type" to "session_closed",
            "session_id" to state.sessionId.toString(),
            "received_frames" to state.frames.size,
            "closed_at" to endedAt.toString(),
        )
        session.sendMessage(TextMessage(objectMapper.writeValueAsString(closed)))
        session.close(CloseStatus.NORMAL)
    }

    private fun sendError(session: WebSocketSession, sessionId: String?, code: String, message: String) {
        val payload = mutableMapOf<String, Any?>(
            "type" to "error",
            "code" to code,
            "message" to message,
            "timestamp" to OffsetDateTime.now(ZoneOffset.UTC).toString(),
        )
        if (sessionId != null) payload["session_id"] = sessionId
        runCatching {
            session.sendMessage(TextMessage(objectMapper.writeValueAsString(payload)))
        }
    }

    private fun extractHomeId(session: WebSocketSession): String? {
        val path = session.uri?.path ?: return null
        return path.substringAfterLast("/").takeIf { it.isNotBlank() }
    }

    companion object {
        private const val ATTR_HOME_ID = "homeId"
        private const val RAW_CSI_COLLECTION = "raw_csi_chunks"
    }
}
