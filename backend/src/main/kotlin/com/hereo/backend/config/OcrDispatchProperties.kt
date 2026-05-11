package com.hereo.backend.config

import org.springframework.boot.context.properties.ConfigurationProperties

@ConfigurationProperties(prefix = "ocr.dispatch")
data class OcrDispatchProperties(
    val mode: OcrDispatchMode = OcrDispatchMode.MQ,
    val fastapiBaseUrl: String = "http://localhost:8010",
    val fastapiTimeoutMillis: Long = 3_000,
    val fallbackToMq: Boolean = true,
) {
    init {
        require(fastapiBaseUrl.isNotBlank()) { "ocr.dispatch.fastapi-base-url must not be blank" }
        require(fastapiTimeoutMillis > 0) { "ocr.dispatch.fastapi-timeout-millis must be positive" }
    }
}

enum class OcrDispatchMode {
    MQ,
    FASTAPI,
}
