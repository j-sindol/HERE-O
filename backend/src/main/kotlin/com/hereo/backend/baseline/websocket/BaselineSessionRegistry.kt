package com.hereo.backend.baseline.websocket

import org.springframework.stereotype.Component
import java.time.OffsetDateTime
import java.util.Collections
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

@Component
class BaselineSessionRegistry {

    private val sessions = ConcurrentHashMap<String, BaselineSession>()

    fun tryRegister(homeId: String, sessionId: UUID, startedAt: OffsetDateTime): Boolean {
        val session = BaselineSession(
            homeId = homeId,
            sessionId = sessionId,
            startedAt = startedAt,
            // afterConnectionClosed 등 다른 스레드와 race 가능. 순차 add 보장 위해 synchronizedList 사용
            frames = Collections.synchronizedList(mutableListOf()),
        )
        return sessions.putIfAbsent(homeId, session) == null
    }

    fun get(homeId: String): BaselineSession? = sessions[homeId]

    fun unregister(homeId: String): BaselineSession? = sessions.remove(homeId)

    fun has(homeId: String): Boolean = sessions.containsKey(homeId)

    class BaselineSession(
        val homeId: String,
        val sessionId: UUID,
        val startedAt: OffsetDateTime,
        val frames: MutableList<MutableMap<String, Any?>>,
        var nNodes: Int = 0,
        var nAntennas: Int = 0,
        var nSubcarriers: Int = 0,
        var expectedFrames: Int = 0,
    )
}
