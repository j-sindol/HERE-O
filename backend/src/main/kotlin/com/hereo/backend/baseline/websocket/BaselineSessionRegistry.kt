package com.hereo.backend.baseline.websocket

import org.slf4j.LoggerFactory
import org.springframework.data.redis.core.RedisTemplate
import org.springframework.stereotype.Component
import software.amazon.awssdk.services.s3.model.CompletedPart
import java.io.ByteArrayOutputStream
import java.time.Duration
import java.time.OffsetDateTime
import java.util.Optional
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.atomic.AtomicInteger

@Component
class BaselineSessionRegistry(
    // Redis 분산 락: cloud 프로파일에서만 주입됨
    private val redisTemplate: Optional<RedisTemplate<String, String>>,
) {
    private val log = LoggerFactory.getLogger(BaselineSessionRegistry::class.java)

    // 세션 데이터(ByteArrayOutputStream 등 직렬화 불가)는 JVM에만 보관
    private val localSessions = ConcurrentHashMap<String, BaselineSession>()

    companion object {
        private const val LOCK_PREFIX = "baseline:lock:"
        // Baseline 최대 세션 시간 2시간 — 비정상 종료 시 락 자동 해제
        private val LOCK_TTL = Duration.ofHours(2)
    }

    fun tryRegister(homeId: String, sessionId: UUID, startedAt: OffsetDateTime): Boolean {
        // cloud 프로파일: Redis SETNX로 분산 락 획득 시도
        // 다른 인스턴스가 이미 같은 homeId로 세션을 잡고 있으면 false 반환
        if (redisTemplate.isPresent) {
            val locked = redisTemplate.get()
                .opsForValue()
                .setIfAbsent("$LOCK_PREFIX$homeId", sessionId.toString(), LOCK_TTL)
            if (locked != true) {
                log.info("baseline 분산 락 획득 실패 (다른 인스턴스가 점유 중): homeId={}", homeId)
                return false
            }
        }

        val session = BaselineSession(homeId = homeId, sessionId = sessionId, startedAt = startedAt)
        val registered = localSessions.putIfAbsent(homeId, session) == null

        // 로컬 등록 실패 시 Redis 락도 해제 (동일 인스턴스 중복 방지)
        if (!registered && redisTemplate.isPresent) {
            redisTemplate.get().delete("$LOCK_PREFIX$homeId")
        }
        return registered
    }

    fun get(homeId: String): BaselineSession? = localSessions[homeId]

    fun has(homeId: String): Boolean {
        // 로컬 세션이 있으면 즉시 true
        if (localSessions.containsKey(homeId)) return true
        // cloud 프로파일: Redis 락도 확인 (다른 인스턴스가 잡고 있을 수 있음)
        // → afterConnectionEstablished에서 TCP 연결 전에 차단 가능
        if (redisTemplate.isPresent) {
            return redisTemplate.get().hasKey("$LOCK_PREFIX$homeId") == true
        }
        return false
    }

    fun unregister(homeId: String): BaselineSession? {
        // Redis 분산 락 해제
        if (redisTemplate.isPresent) {
            redisTemplate.get().delete("$LOCK_PREFIX$homeId")
        }
        return localSessions.remove(homeId)
    }

    class BaselineSession(
        val homeId: String,
        val sessionId: UUID,
        val startedAt: OffsetDateTime,
        var nNodes: Int = 0,
        var nAntennas: Int = 0,
        var nSubcarriers: Int = 0,
        var expectedFrames: Int = 0,
        var s3Key: String = "",
        var uploadId: String = "",
        val partBuffer: ByteArrayOutputStream = ByteArrayOutputStream(),
        val completedParts: MutableList<CompletedPart> = CopyOnWriteArrayList(),
        val partNumber: AtomicInteger = AtomicInteger(0),
        val receivedFrameCount: AtomicInteger = AtomicInteger(0),
    )
}
