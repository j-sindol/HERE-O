package com.hereo.backend.device.messaging

import com.hereo.backend.entity.PersonPosition
import org.springframework.stereotype.Component
import java.math.BigDecimal
import java.time.OffsetDateTime
import java.util.concurrent.ConcurrentHashMap

@Component
class LiveStateCache {

    private val cache = ConcurrentHashMap<String, LiveState>()

    fun put(homeId: String, state: LiveState) {
        cache[homeId] = state
    }

    fun get(homeId: String): LiveState? = cache[homeId]

    fun snapshot(): Map<String, LiveState> = HashMap(cache)

    fun remove(homeId: String) {
        cache.remove(homeId)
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
