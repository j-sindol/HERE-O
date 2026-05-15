package com.hereo.backend.device.messaging

import com.fasterxml.jackson.databind.ObjectMapper
import com.hereo.backend.entity.PersonPosition
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.data.redis.core.RedisTemplate
import org.springframework.stereotype.Component
import java.math.BigDecimal
import java.time.Duration
import java.time.OffsetDateTime
import java.util.concurrent.ConcurrentHashMap

@Component
class LiveStateCache(
    // Redis가 설정된 경우(cloud 프로파일)만 주입됨, 아니면 null
    @Autowired(required = false)
    private val redisTemplate: RedisTemplate<String, String>?,
    @Qualifier("redisObjectMapper") @Autowired(required = false)
    private val objectMapper: ObjectMapper?,
) {
    private val log = LoggerFactory.getLogger(LiveStateCache::class.java)
    private val jvmCache = ConcurrentHashMap<String, LiveState>()
    private val useRedis = redisTemplate != null

    companion object {
        private const val KEY_PREFIX = "hereo:live:"
        private val TTL = Duration.ofSeconds(30)
    }

    init {
        log.info("LiveStateCache 구현: {}", if (useRedis) "Redis" else "JVM ConcurrentHashMap")
    }

    fun put(homeId: String, state: LiveState) {
        if (useRedis) {
            val json = objectMapper!!.writeValueAsString(state)
            redisTemplate!!.opsForValue().set("$KEY_PREFIX$homeId", json, TTL)
        } else {
            jvmCache[homeId] = state
        }
    }

    fun get(homeId: String): LiveState? {
        return if (useRedis) {
            val json = redisTemplate!!.opsForValue().get("$KEY_PREFIX$homeId") ?: return null
            objectMapper!!.readValue(json, LiveState::class.java)
        } else {
            jvmCache[homeId]
        }
    }

    fun snapshot(): Map<String, LiveState> {
        return if (useRedis) {
            val keys = redisTemplate!!.keys("$KEY_PREFIX*") ?: return emptyMap()
            keys.mapNotNull { key ->
                val homeId = key.removePrefix(KEY_PREFIX)
                val json = redisTemplate.opsForValue().get(key) ?: return@mapNotNull null
                val state = runCatching { objectMapper!!.readValue(json, LiveState::class.java) }
                    .getOrNull() ?: return@mapNotNull null
                homeId to state
            }.toMap()
        } else {
            HashMap(jvmCache)
        }
    }

    fun remove(homeId: String) {
        if (useRedis) {
            redisTemplate!!.delete("$KEY_PREFIX$homeId")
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
