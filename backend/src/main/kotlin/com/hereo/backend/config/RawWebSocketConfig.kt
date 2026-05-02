package com.hereo.backend.config

import com.hereo.backend.baseline.websocket.BaselineWebSocketHandler
import org.springframework.context.annotation.Configuration
import org.springframework.web.socket.config.annotation.EnableWebSocket
import org.springframework.web.socket.config.annotation.WebSocketConfigurer
import org.springframework.web.socket.config.annotation.WebSocketHandlerRegistry

@Configuration
@EnableWebSocket
class RawWebSocketConfig(
    private val baselineWebSocketHandler: BaselineWebSocketHandler,
) : WebSocketConfigurer {

    override fun registerWebSocketHandlers(registry: WebSocketHandlerRegistry) {
        registry.addHandler(baselineWebSocketHandler, "/ws/baseline/*")
            .setAllowedOriginPatterns("*")
    }
}
