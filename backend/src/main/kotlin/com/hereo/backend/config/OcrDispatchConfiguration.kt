package com.hereo.backend.config

import java.time.Duration
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.boot.context.properties.EnableConfigurationProperties
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.http.client.SimpleClientHttpRequestFactory
import org.springframework.web.client.RestClient

@Configuration
@EnableConfigurationProperties(OcrDispatchProperties::class)
class OcrDispatchConfiguration {

    @Bean
    @Qualifier("ocrFastApiRestClient")
    fun ocrFastApiRestClient(
        builder: RestClient.Builder,
        properties: OcrDispatchProperties,
    ): RestClient {
        val timeout = Duration.ofMillis(properties.fastapiTimeoutMillis)
        val requestFactory = SimpleClientHttpRequestFactory().apply {
            setConnectTimeout(timeout)
            setReadTimeout(timeout)
        }
        return builder
            .baseUrl(properties.fastapiBaseUrl.trimEnd('/'))
            .requestFactory(requestFactory)
            .build()
    }
}
