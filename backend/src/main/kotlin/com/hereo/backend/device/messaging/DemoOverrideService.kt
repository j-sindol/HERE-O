package com.hereo.backend.device.messaging

import org.springframework.stereotype.Component
import java.util.concurrent.ConcurrentHashMap

/**
 * 시연용 재실 override 상태(in-memory). 서버 재시작 시 초기화.
 * LiveStateCache / DB 는 건드리지 않고, BuildingLiveBroadcaster 전송 단계에서만 사용한다.
 */
@Component
class DemoOverrideService {

    private val enabled = ConcurrentHashMap<String, Boolean>()

    fun toggle(homeId: String): Boolean {
        val next = !(enabled[homeId] ?: false)
        enabled[homeId] = next
        return next
    }

    fun isEnabled(homeId: String): Boolean = enabled[homeId] ?: false
}
