package com.hereo.backend.config

import com.fasterxml.jackson.databind.ObjectMapper
import com.fasterxml.jackson.databind.PropertyNamingStrategies
import com.fasterxml.jackson.databind.SerializationFeature
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule
import com.fasterxml.jackson.module.kotlin.registerKotlinModule
import org.springframework.amqp.core.Binding
import org.springframework.amqp.core.BindingBuilder
import org.springframework.amqp.core.DirectExchange
import org.springframework.amqp.core.Queue
import org.springframework.amqp.core.QueueBuilder
import org.springframework.amqp.rabbit.config.SimpleRabbitListenerContainerFactory
import org.springframework.amqp.rabbit.connection.ConnectionFactory
import org.springframework.amqp.rabbit.core.RabbitTemplate
import org.springframework.amqp.support.converter.Jackson2JsonMessageConverter
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.context.annotation.Primary
import org.springframework.context.annotation.Profile

@Configuration
@Profile("!cloud")
class RabbitMqConfiguration {

    @Bean
    fun rabbitObjectMapper(): ObjectMapper = ObjectMapper()
        .registerKotlinModule()
        .registerModule(JavaTimeModule())
        .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS)
        .setPropertyNamingStrategy(PropertyNamingStrategies.SNAKE_CASE)

    /**
     * MongoDB 문서 변환용 ObjectMapper. RabbitMQ 와 분리된 이유: mongo 인덱스가 camelCase 로 정의되어
     * 있어 snake_case naming strategy 를 적용하면 안 됨.
     * @Primary: REST/WebSocket auto-configuration 이 기본 ObjectMapper 를 필요로 할 때 camelCase 가 적합.
     */
    @Bean @Primary
    fun mongoObjectMapper(): ObjectMapper = ObjectMapper()
        .registerKotlinModule()
        .registerModule(JavaTimeModule())
        .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS)

    @Bean
    fun jackson2JsonMessageConverter(
        @Qualifier("rabbitObjectMapper") rabbitObjectMapper: ObjectMapper,
    ): Jackson2JsonMessageConverter = Jackson2JsonMessageConverter(rabbitObjectMapper)

    @Bean
    fun rabbitTemplate(
        connectionFactory: ConnectionFactory,
        converter: Jackson2JsonMessageConverter,
    ): RabbitTemplate = RabbitTemplate(connectionFactory).apply {
        messageConverter = converter
    }

    @Bean
    fun hereoDirectExchange(): DirectExchange = DirectExchange(EXCHANGE, true, false)

    @Bean
    fun hereoDlxExchange(): DirectExchange = DirectExchange(DLX, true, false)

    // ── 메인 큐 (DLQ 연결) ────────────────────────────────────────────────────

    @Bean
    fun baselineComputeQueue(): Queue = QueueBuilder.durable(QUEUE_BASELINE_COMPUTE)
        .withArgument("x-dead-letter-exchange", DLX)
        .withArgument("x-dead-letter-routing-key", "$QUEUE_BASELINE_COMPUTE.dlq")
        .build()

    @Bean
    fun baselineComputeBinding(
        baselineComputeQueue: Queue,
        hereoDirectExchange: DirectExchange,
    ): Binding = BindingBuilder.bind(baselineComputeQueue).to(hereoDirectExchange).with(RK_BASELINE_COMPUTE)

    @Bean
    fun ocrRequestQueue(): Queue = QueueBuilder.durable(QUEUE_OCR_REQUEST)
        .withArgument("x-dead-letter-exchange", DLX)
        .withArgument("x-dead-letter-routing-key", "$QUEUE_OCR_REQUEST.dlq")
        .build()

    @Bean
    fun ocrRequestBinding(
        ocrRequestQueue: Queue,
        hereoDirectExchange: DirectExchange,
    ): Binding = BindingBuilder.bind(ocrRequestQueue).to(hereoDirectExchange).with(RK_OCR_REQUEST)

    @Bean
    fun baselineResultQueue(): Queue = QueueBuilder.durable(QUEUE_BASELINE_RESULT)
        .withArgument("x-dead-letter-exchange", DLX)
        .withArgument("x-dead-letter-routing-key", "$QUEUE_BASELINE_RESULT.dlq")
        .build()

    @Bean
    fun baselineResultBinding(
        baselineResultQueue: Queue,
        hereoDirectExchange: DirectExchange,
    ): Binding = BindingBuilder.bind(baselineResultQueue).to(hereoDirectExchange).with(RK_BASELINE_RESULT)

    @Bean
    fun ocrResultQueue(): Queue = QueueBuilder.durable(QUEUE_OCR_RESULT)
        .withArgument("x-dead-letter-exchange", DLX)
        .withArgument("x-dead-letter-routing-key", "$QUEUE_OCR_RESULT.dlq")
        .build()

    @Bean
    fun ocrResultBinding(
        ocrResultQueue: Queue,
        hereoDirectExchange: DirectExchange,
    ): Binding = BindingBuilder.bind(ocrResultQueue).to(hereoDirectExchange).with(RK_OCR_RESULT)

    @Bean
    fun rabbitListenerContainerFactory(
        connectionFactory: ConnectionFactory,
        converter: Jackson2JsonMessageConverter,
    ): SimpleRabbitListenerContainerFactory = SimpleRabbitListenerContainerFactory().apply {
        setConnectionFactory(connectionFactory)
        setMessageConverter(converter)
    }

    companion object {
        private const val EXCHANGE = "hereo.direct"
        private const val DLX = "hereo.dlx"
        private const val QUEUE_BASELINE_COMPUTE = "baseline.compute"
        private const val RK_BASELINE_COMPUTE = "baseline.compute"
        private const val QUEUE_OCR_REQUEST = "ocr.request"
        private const val RK_OCR_REQUEST = "ocr.request"
        private const val QUEUE_BASELINE_RESULT = "baseline.result"
        private const val RK_BASELINE_RESULT = "baseline.result"
        private const val QUEUE_OCR_RESULT = "ocr.result"
        private const val RK_OCR_RESULT = "ocr.result"
    }
}
