package com.hereo.backend.config

import com.fasterxml.jackson.databind.ObjectMapper
import com.fasterxml.jackson.databind.PropertyNamingStrategies
import com.fasterxml.jackson.databind.SerializationFeature
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule
import com.fasterxml.jackson.module.kotlin.registerKotlinModule
import jakarta.jms.Session
import org.apache.activemq.ActiveMQSslConnectionFactory
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.beans.factory.annotation.Value
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.context.annotation.Profile
import org.springframework.jms.annotation.EnableJms
import org.springframework.jms.config.DefaultJmsListenerContainerFactory
import org.springframework.jms.core.JmsTemplate
import org.springframework.jms.support.converter.MappingJackson2MessageConverter
import org.springframework.jms.support.converter.MessageConverter
import org.springframework.jms.support.converter.MessageType

@Configuration
@Profile("cloud")
@EnableJms
class ActiveMqConfiguration {

    @Value("\${activemq.broker-url}")
    private lateinit var brokerUrl: String

    @Value("\${activemq.user}")
    private lateinit var user: String

    @Value("\${activemq.password}")
    private lateinit var password: String

    @Bean("activeMqConnectionFactory")
    fun activeMqConnectionFactory(): ActiveMQSslConnectionFactory =
        ActiveMQSslConnectionFactory(brokerUrl).apply {
            userName = user
            this.password = password
            // Amazon MQ는 정식 CA 서명 인증서 사용 → 기본 JVM trust store로 검증 가능
        }

    // RabbitMqConfiguration이 cloud 프로파일에서 비활성화되므로 여기서 대신 선언
    @Bean @org.springframework.context.annotation.Primary
    fun mongoObjectMapper(): ObjectMapper = ObjectMapper()

    @Bean("activeMqObjectMapper")
    fun activeMqObjectMapper(): ObjectMapper = ObjectMapper()
        .registerKotlinModule()
        .registerModule(JavaTimeModule())
        .disable(SerializationFeature.WRITE_DATES_AS_TIMESTAMPS)
        .setPropertyNamingStrategy(PropertyNamingStrategies.SNAKE_CASE)

    @Bean("activeMqMessageConverter")
    fun activeMqMessageConverter(
        @Qualifier("activeMqObjectMapper") objectMapper: ObjectMapper,
    ): MessageConverter = MappingJackson2MessageConverter().apply {
        setTargetType(MessageType.TEXT)
        setTypeIdPropertyName("_type")
        setObjectMapper(objectMapper)
    }

    @Bean
    fun jmsTemplate(
        @Qualifier("activeMqConnectionFactory") connectionFactory: ActiveMQSslConnectionFactory,
        @Qualifier("activeMqMessageConverter") converter: MessageConverter,
    ): JmsTemplate = JmsTemplate(connectionFactory).apply {
        messageConverter = converter
        isPubSubDomain = false  // Queue 방식 (Point-to-Point)
    }

    @Bean("jmsListenerContainerFactory")
    fun jmsListenerContainerFactory(
        @Qualifier("activeMqConnectionFactory") connectionFactory: ActiveMQSslConnectionFactory,
        @Qualifier("activeMqMessageConverter") converter: MessageConverter,
    ): DefaultJmsListenerContainerFactory = DefaultJmsListenerContainerFactory().apply {
        setConnectionFactory(connectionFactory)
        setMessageConverter(converter)
        setSessionAcknowledgeMode(Session.CLIENT_ACKNOWLEDGE)
        setConcurrency("1-3")
    }
}
