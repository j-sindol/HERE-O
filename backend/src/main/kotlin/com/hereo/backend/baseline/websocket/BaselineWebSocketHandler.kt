package com.hereo.backend.baseline.websocket

import com.fasterxml.jackson.databind.ObjectMapper
import com.hereo.backend.baseline.messaging.BaselineComputeMessage
import com.hereo.backend.baseline.messaging.BaselineComputeProducer
import com.hereo.backend.baseline.websocket.BaselineCsiS3Uploader.Companion.PART_SIZE_BYTES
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
    private val baselineCsiS3Uploader: BaselineCsiS3Uploader,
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
            // S3 Multipart Abort — 비정상 종료 시 미완성 업로드 정리
            if (active.uploadId.isNotBlank()) {
                baselineCsiS3Uploader.abortMultipart(active.s3Key, active.uploadId)
            }
        }
    }

    private fun handleSessionStart(
        session: WebSocketSession,
        homeId: String,
        node: com.fasterxml.jackson.databind.JsonNode,
    ) {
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

        // S3 Multipart 업로드 시작
        runCatching {
            val (s3Key, uploadId) = baselineCsiS3Uploader.initiateMultipart(homeId, sessionId)
            state.s3Key = s3Key
            state.uploadId = uploadId
        }.onFailure {
            log.error("S3 multipart initiate failed: homeId={}, sessionId={}", homeId, sessionId, it)
            sendError(session, sessionId.toString(), "S3_INITIATE_FAILED", "S3 upload init failed")
            baselineSessionRegistry.unregister(homeId)
            runCatching { session.close(CloseStatus.SERVER_ERROR) }
            return
        }

        // MongoDB에 세션 메타 먼저 저장 (frames 배열 없음)
        val metaDoc = Document().apply {
            put("session_id", sessionId.toString())
            put("home_id", homeId)
            put("started_at", startedAt.toString())
            put("s3_key", state.s3Key)
            put("n_nodes", state.nNodes)
            put("n_antennas", state.nAntennas)
            put("n_subcarriers", state.nSubcarriers)
            put("expected_frames", state.expectedFrames)
        }
        runCatching { mongoTemplate.insert(metaDoc, RAW_CSI_COLLECTION) }
            .onFailure { log.warn("baseline meta mongo save failed: homeId={}", homeId, it) }

        val ack = mapOf(
            "type" to "session_ack",
            "session_id" to sessionId.toString(),
            "home_id" to homeId,
            "accepted_at" to OffsetDateTime.now(ZoneOffset.UTC).toString(),
        )
        session.sendMessage(TextMessage(objectMapper.writeValueAsString(ack)))
        log.info("baseline session started: homeId={}, sessionId={}, s3Key={}", homeId, sessionId, state.s3Key)
    }

    private fun handleCsiFrame(
        session: WebSocketSession,
        homeId: String,
        node: com.fasterxml.jackson.databind.JsonNode,
    ) {
        val state = baselineSessionRegistry.get(homeId) ?: run {
            sendError(session, null, "NO_ACTIVE_SESSION", "session_start not received")
            return
        }

        // JSONL: 프레임 1개를 JSON 한 줄로 직렬화
        val frameJson = objectMapper.writeValueAsString(
            mapOf(
                "esp_num" to node.get("esp_num")?.asInt(),
                "sequence" to node.get("sequence")?.asInt(),
                "freq_mhz" to node.get("freq_mhz")?.asInt(),
                "rssi" to node.get("rssi")?.asInt(),
                "noise_floor" to node.get("noise_floor")?.asInt(),
                "iq" to objectMapper.convertValue(node.get("iq"), List::class.java),
                "timestamp" to node.get("timestamp")?.asText(),
            )
        )
        val lineBytes = (frameJson + "\n").toByteArray(Charsets.UTF_8)

        synchronized(state.partBuffer) {
            state.partBuffer.write(lineBytes)
            state.receivedFrameCount.incrementAndGet()

            // 버퍼가 5MB 이상이면 비동기 Part 업로드
            if (state.partBuffer.size() >= PART_SIZE_BYTES) {
                val partData = state.partBuffer.toByteArray()
                state.partBuffer.reset()
                val partNum = state.partNumber.incrementAndGet()
                baselineCsiS3Uploader.uploadPartAsync(
                    state.s3Key, state.uploadId, partNum, partData, state.completedParts,
                )
            }
        }
    }

    private fun handleSessionEnd(
        session: WebSocketSession,
        homeId: String,
        node: com.fasterxml.jackson.databind.JsonNode,
    ) {
        val state = baselineSessionRegistry.unregister(homeId) ?: run {
            sendError(session, null, "NO_ACTIVE_SESSION", "session_start not received")
            return
        }
        val totalFramesSent = node.get("total_frames_sent")?.asInt() ?: state.receivedFrameCount.get()
        val endedAt = OffsetDateTime.now(ZoneOffset.UTC)

        // 남은 버퍼를 마지막 Part로 업로드 + Multipart Complete
        val lastPartNum = state.partNumber.incrementAndGet()
        val lastData = synchronized(state.partBuffer) { state.partBuffer.toByteArray() }

        runCatching {
            baselineCsiS3Uploader.completeMultipart(
                state.s3Key, state.uploadId, lastData, state.completedParts, lastPartNum,
            )
        }.onFailure {
            log.error(
                "baseline S3 multipart complete failed: homeId={}, sessionId={}",
                homeId, state.sessionId, it,
            )
            sendError(session, state.sessionId.toString(), "S3_COMPLETE_FAILED", "S3 multipart complete failed")
            baselineCsiS3Uploader.abortMultipart(state.s3Key, state.uploadId)
            runCatching { session.close(CloseStatus.SERVER_ERROR) }
            return
        }

        // MongoDB 메타 업데이트 (received_frames, ended_at)
        runCatching {
            mongoTemplate.getCollection(RAW_CSI_COLLECTION).updateOne(
                org.bson.Document("session_id", state.sessionId.toString()),
                org.bson.Document("\$set", org.bson.Document().apply {
                    put("ended_at", endedAt.toString())
                    put("total_frames_sent", totalFramesSent)
                    put("received_frames", state.receivedFrameCount.get())
                }),
            )
        }.onFailure {
            log.warn("baseline meta update failed: homeId={}, sessionId={}", homeId, state.sessionId, it)
        }

        // baseline.compute MQ 발행
        val s3Url = runCatching {
            baselineCsiS3Uploader.generatePresignedGetUrl(state.s3Key)
        }.getOrElse {
            log.warn("presigned URL 생성 실패: s3Key={}", state.s3Key, it)
            ""
        }

        runCatching {
            baselineComputeProducer.publish(
                BaselineComputeMessage(
                    sessionId = state.sessionId,
                    homeId = state.homeId,
                    s3RawCsiKey = state.s3Key,
                    s3RawCsiUrl = s3Url,
                    nFrames = state.receivedFrameCount.get(),
                    nNodes = state.nNodes,
                    nSubcarriers = state.nSubcarriers,
                    requestedAt = endedAt,
                )
            )
        }.onFailure {
            log.error(
                "baseline.compute publish failed: homeId={}, sessionId={}, s3Key={}",
                homeId, state.sessionId, state.s3Key, it,
            )
            sendError(session, state.sessionId.toString(), "PUBLISH_FAILED", "baseline compute enqueue failed")
            runCatching { session.close(CloseStatus.SERVER_ERROR) }
            return
        }

        log.info(
            "baseline session ended: homeId={}, sessionId={}, frames={}, s3Key={}",
            homeId, state.sessionId, state.receivedFrameCount.get(), state.s3Key,
        )

        val closed = mapOf(
            "type" to "session_closed",
            "session_id" to state.sessionId.toString(),
            "received_frames" to state.receivedFrameCount.get(),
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
