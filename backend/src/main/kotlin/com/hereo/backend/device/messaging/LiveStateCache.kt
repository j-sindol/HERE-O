package com.hereo.backend.device.messaging

import com.fasterxml.jackson.databind.ObjectMapper
import com.hereo.backend.entity.PersonPosition
import org.slf4j.LoggerFactory
import org.springframework.data.redis.core.RedisTemplate
import org.springframework.stereotype.Component
import java.math.BigDecimal
import java.time.Duration
import java.time.OffsetDateTime
import java.util.Optional
import java.util.concurrent.ConcurrentHashMap

@Component
class LiveStateCache(
    // Optional로 선언 → Redis Bean 없으면 Optional.empty() 주입
    // cloud 프로파일: RedisTemplate Bean 존재 → Optional.of(...)
    // prod 프로파일:  RedisTemplate Bean 없음  → Optional.empty()
    private val redisTemplate: Optional<RedisTemplate<String, String>>,
    private val objectMapper: Optional<ObjectMapper>,
) {
    private val log = LoggerFactory.getLogger(LiveStateCache::class.java)
    private val jvmCache = ConcurrentHashMap<String, LiveState>()
    private val useRedis = redisTemplate.isPresent

    companion object {
        private const val KEY_PREFIX = "hereo:live:"
        private val TTL = Duration.ofSeconds(30)
    }

    init {
        log.info("LiveStateCache 구현: {}", if (useRedis) "Redis" else "JVM ConcurrentHashMap")
    }

    fun put(homeId: String, state: LiveState) {
        if (useRedis) {
            val json = objectMapper.get().writeValueAsString(state)
            redisTemplate.get().opsForValue().set("$KEY_PREFIX$homeId", json, TTL)
        } else {
            jvmCache[homeId] = state
        }
    }

    fun get(homeId: String): LiveState? {
        return if (useRedis) {
            val json = redisTemplate.get().opsForValue().get("$KEY_PREFIX$homeId") ?: return null
            objectMapper.get().readValue(json, LiveState::class.java)
        } else {
            jvmCache[homeId]
        }
    }

    fun snapshot(): Map<String, LiveState> {
        return if (useRedis) {
            val redis = redisTemplate.get()
            val mapper = objectMapper.get()
            val keys = redis.keys("$KEY_PREFIX*") ?: return emptyMap()
            keys.mapNotNull { key ->
                val homeId = key.removePrefix(KEY_PREFIX)
                val json = redis.opsForValue().get(key) ?: return@mapNotNull null
                val state = runCatching { mapper.readValue(json, LiveState::class.java) }
                    .getOrNull() ?: return@mapNotNull null
                homeId to state
            }.toMap()
        } else {
            HashMap(jvmCache)
        }
    }

    fun remove(homeId: String) {
        if (useRedis) {
            redisTemplate.get().delete("$KEY_PREFIX$homeId")
        } else {
            jvmCache.remove(homeId)
        }
    }

    data class LiveState(
        val personCount: Int,
        val status: String,
        val personPositions: List<PersonPosition>,
        val aliveEspNodes: List<AliveEspNode>,
        val lastSignalAt: OffsetDateTime,
    )

    data class AliveEspNode(
        val espNum: Int,
        val x: BigDecimal,
        val y: BigDecimal,
        val lastSeenAt: OffsetDateTime,
    )
}
