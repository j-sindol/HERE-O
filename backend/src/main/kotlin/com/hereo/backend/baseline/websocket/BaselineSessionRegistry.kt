package com.hereo.backend.baseline.websocket

import org.springframework.stereotype.Component
import software.amazon.awssdk.services.s3.model.CompletedPart
import java.io.ByteArrayOutputStream
import java.time.OffsetDateTime
import java.util.UUID
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicInteger

@Component
class BaselineSessionRegistry {

    private val sessions = ConcurrentHashMap<String, BaselineSession>()

    fun tryRegister(homeId: String, sessionId: UUID, startedAt: OffsetDateTime): Boolean {
        val session = BaselineSession(homeId = homeId, sessionId = sessionId, startedAt = startedAt)
        return sessions.putIfAbsent(homeId, session) == null
    }

    fun get(homeId: String): BaselineSession? = sessions[homeId]

    fun unregister(homeId: String): BaselineSession? = sessions.remove(homeId)

    fun has(homeId: String): Boolean = sessions.containsKey(homeId)

    class BaselineSession(
        val homeId: String,
        val sessionId: UUID,
        val startedAt: OffsetDateTime,
        var nNodes: Int = 0,
        var nAntennas: Int = 0,
        var nSubcarriers: Int = 0,
        var expectedFrames: Int = 0,
        // S3 Multipart state (raw CSI)
        var s3Key: String = "",
        var uploadId: String = "",
        val partBuffer: ByteArrayOutputStream = ByteArrayOutputStream(),
        val completedParts: MutableList<CompletedPart> = CopyOnWriteArrayList(),
        val partNumber: AtomicInteger = AtomicInteger(0),
        val receivedFrameCount: AtomicInteger = AtomicInteger(0),
        // collection_artifacts (RPi 전송 시 설정)
        @Volatile var artifactEventsJson: String? = null,
        @Volatile var artifactLabeledEventsJson: String? = null,
        @Volatile var artifactRunMetaJson: String? = null,
        @Volatile var artifactMatchSummary: ArtifactMatchSummary? = null,
    )

    data class ArtifactMatchSummary(
        val eventCount: Int,
        val rawFrameCount: Int,
        val labeledEventCount: Int,
        val matchWindowMs: Int,
        val withinWindowCount: Int,
        val deltaMinMs: Long,
        val deltaP50Ms: Long,
        val deltaP95Ms: Long,
        val deltaMaxMs: Long,
    )
}
