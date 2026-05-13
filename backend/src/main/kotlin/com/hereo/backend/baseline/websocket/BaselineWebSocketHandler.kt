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
            "collection_artifacts" -> handleCollectionArtifacts(session, homeId, node)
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

    private fun handleCollectionArtifacts(
        session: WebSocketSession,
        homeId: String,
        node: com.fasterxml.jackson.databind.JsonNode,
    ) {
        val state = baselineSessionRegistry.get(homeId) ?: run {
            sendError(session, null, "NO_ACTIVE_SESSION", "session_start not received")
            return
        }
        // events / labeled_events / run_meta 를 JSON 문자열로 보존
        state.artifactEventsJson = node.get("events")?.let { objectMapper.writeValueAsString(it) }
        state.artifactLabeledEventsJson = node.get("labeled_events")?.let { objectMapper.writeValueAsString(it) }
        state.artifactRunMetaJson = node.get("run_meta")?.let { objectMapper.writeValueAsString(it) }

        val ms = node.get("match_summary")
        if (ms != null) {
            state.artifactMatchSummary = BaselineSessionRegistry.ArtifactMatchSummary(
                eventCount = ms.get("event_count")?.asInt() ?: 0,
                rawFrameCount = ms.get("raw_frame_count")?.asInt() ?: 0,
                labeledEventCount = ms.get("labeled_event_count")?.asInt() ?: 0,
                matchWindowMs = ms.get("match_window_ms")?.asInt() ?: 0,
                withinWindowCount = ms.get("within_window_count")?.asInt() ?: 0,
                deltaMinMs = ms.get("delta_min_ms")?.asLong() ?: 0L,
                deltaP50Ms = ms.get("delta_p50_ms")?.asLong() ?: 0L,
                deltaP95Ms = ms.get("delta_p95_ms")?.asLong() ?: 0L,
                deltaMaxMs = ms.get("delta_max_ms")?.asLong() ?: 0L,
            )
        }
        log.info(
            "collection_artifacts received: homeId={}, events={}, labeled={}, matchSummary={}",
            homeId,
            state.artifactEventsJson?.length ?: 0,
            state.artifactLabeledEventsJson?.length ?: 0,
            state.artifactMatchSummary != null,
        )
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

        // 1. raw CSI Multipart Complete
        val lastPartNum = state.partNumber.incrementAndGet()
        val lastData = synchronized(state.partBuffer) { state.partBuffer.toByteArray() }
        runCatching {
            baselineCsiS3Uploader.completeMultipart(
                state.s3Key, state.uploadId, lastData, state.completedParts, lastPartNum,
            )
        }.onFailure {
            log.error("baseline S3 multipart complete failed: homeId={}, sessionId={}", homeId, state.sessionId, it)
            sendError(session, state.sessionId.toString(), "S3_COMPLETE_FAILED", "S3 multipart complete failed")
            baselineCsiS3Uploader.abortMultipart(state.s3Key, state.uploadId)
            runCatching { session.close(CloseStatus.SERVER_ERROR) }
            return
        }

        // 2. collection artifacts S3 업로드 (events / labeled_events / run_meta)
        val baseS3Prefix = "baseline/${state.homeId}/${state.sessionId}"
        var s3EventsKey: String? = null; var s3EventsUrl: String? = null
        var s3LabeledEventsKey: String? = null; var s3LabeledEventsUrl: String? = null
        var s3RunMetaKey: String? = null; var s3RunMetaUrl: String? = null

        if (state.artifactEventsJson != null || state.artifactLabeledEventsJson != null || state.artifactRunMetaJson != null) {
            runCatching {
                state.artifactEventsJson?.let { json ->
                    baselineCsiS3Uploader.uploadFileAndPresign(
                        "$baseS3Prefix/events.jsonl", json, "application/x-ndjson"
                    ).also { (k, u) -> s3EventsKey = k; s3EventsUrl = u }
                }
                state.artifactLabeledEventsJson?.let { json ->
                    baselineCsiS3Uploader.uploadFileAndPresign(
                        "$baseS3Prefix/events_matched.jsonl", json, "application/x-ndjson"
                    ).also { (k, u) -> s3LabeledEventsKey = k; s3LabeledEventsUrl = u }
                }
                state.artifactRunMetaJson?.let { json ->
                    baselineCsiS3Uploader.uploadFileAndPresign(
                        "$baseS3Prefix/run_meta.json", json, "application/json"
                    ).also { (k, u) -> s3RunMetaKey = k; s3RunMetaUrl = u }
                }
            }.onFailure {
                log.error("artifact S3 upload failed: homeId={}, sessionId={}", homeId, state.sessionId, it)
                sendError(session, state.sessionId.toString(), "ARTIFACT_S3_FAILED", "artifact S3 upload failed")
                runCatching { session.close(CloseStatus.SERVER_ERROR) }
                return
            }
            log.info("artifacts uploaded: homeId={}, events={}, labeled={}, runMeta={}", homeId, s3EventsKey, s3LabeledEventsKey, s3RunMetaKey)
        }

        // 3. MongoDB 메타 업데이트
        runCatching {
            mongoTemplate.getCollection(RAW_CSI_COLLECTION).updateOne(
                org.bson.Document("session_id", state.sessionId.toString()),
                org.bson.Document("\$set", org.bson.Document().apply {
                    put("ended_at", endedAt.toString())
                    put("total_frames_sent", totalFramesSent)
                    put("received_frames", state.receivedFrameCount.get())
                    s3EventsKey?.let { put("s3_events_key", it) }
                    s3LabeledEventsKey?.let { put("s3_labeled_events_key", it) }
                    s3RunMetaKey?.let { put("s3_run_meta_key", it) }
                }),
            )
        }.onFailure {
            log.warn("baseline meta update failed: homeId={}, sessionId={}", homeId, state.sessionId, it)
        }

        // 4. baseline.compute MQ 발행
        val s3RawCsiUrl = runCatching { baselineCsiS3Uploader.generatePresignedGetUrl(state.s3Key) }
            .getOrElse { log.warn("raw CSI presigned URL 실패: {}", state.s3Key, it); "" }
        val ms = state.artifactMatchSummary

        runCatching {
            baselineComputeProducer.publish(
                BaselineComputeMessage(
                    sessionId = state.sessionId,
                    homeId = state.homeId,
                    s3RawCsiKey = state.s3Key,
                    s3RawCsiUrl = s3RawCsiUrl,
                    s3EventsKey = s3EventsKey,
                    s3EventsUrl = s3EventsUrl,
                    s3LabeledEventsKey = s3LabeledEventsKey,
                    s3LabeledEventsUrl = s3LabeledEventsUrl,
                    s3RunMetaKey = s3RunMetaKey,
                    s3RunMetaUrl = s3RunMetaUrl,
                    nEvents = ms?.eventCount,
                    nLabeledEvents = ms?.labeledEventCount,
                    matchWindowMs = ms?.matchWindowMs,
                    matchDeltaP50Ms = ms?.deltaP50Ms,
                    matchDeltaP95Ms = ms?.deltaP95Ms,
                    nFrames = state.receivedFrameCount.get(),
                    nNodes = state.nNodes,
                    nSubcarriers = state.nSubcarriers,
                    requestedAt = endedAt,
                )
            )
        }.onFailure {
            log.error("baseline.compute publish failed: homeId={}, sessionId={}", homeId, state.sessionId, it)
            sendError(session, state.sessionId.toString(), "PUBLISH_FAILED", "baseline compute enqueue failed")
            runCatching { session.close(CloseStatus.SERVER_ERROR) }
            return
        }

        log.info(
            "baseline session ended: homeId={}, sessionId={}, frames={}, artifacts={}",
            homeId, state.sessionId, state.receivedFrameCount.get(),
            if (s3EventsKey != null) "events+labeled+meta" else "raw_only",
        )

        val closedKeys = mutableMapOf<String, Any?>(
            "type" to "session_closed",
            "session_id" to state.sessionId.toString(),
            "received_frames" to state.receivedFrameCount.get(),
            "s3_raw_csi_key" to state.s3Key,
            "closed_at" to endedAt.toString(),
        )
        s3EventsKey?.let { closedKeys["s3_events_key"] = it }
        s3LabeledEventsKey?.let { closedKeys["s3_labeled_events_key"] = it }
        s3RunMetaKey?.let { closedKeys["s3_run_meta_key"] = it }
        session.sendMessage(TextMessage(objectMapper.writeValueAsString(closedKeys)))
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
