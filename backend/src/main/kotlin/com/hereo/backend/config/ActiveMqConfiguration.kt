package com.hereo.backend.config

import com.fasterxml.jackson.databind.ObjectMapper
import com.fasterxml.jackson.databind.PropertyNamingStrategies
import com.fasterxml.jackson.databind.SerializationFeature
import com.fasterxml.jackson.datatype.jsr310.JavaTimeModule
import com.fasterxml.jackson.module.kotlin.registerKotlinModule
import jakarta.jms.Session
import org.apache.activemq.ActiveMQConnectionFactory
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
    fun activeMqConnectionFactory(): ActiveMQConnectionFactory {
        // apply 블록 내 'password'가 factory.password(receiver)로 해석되는 Kotlin 이름 충돌 방지
        // → 3-argument 생성자로 user/password 명시 전달
        return ActiveMQConnectionFactory(user, password, brokerUrl)
    }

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
        @Qualifier("activeMqConnectionFactory") connectionFactory: ActiveMQConnectionFactory,
        @Qualifier("activeMqMessageConverter") converter: MessageConverter,
    ): JmsTemplate = JmsTemplate(connectionFactory).apply {
        messageConverter = converter
        isPubSubDomain = false  // Queue 방식 (Point-to-Point)
    }

    @Bean("jmsListenerContainerFactory")
    fun jmsListenerContainerFactory(
        @Qualifier("activeMqConnectionFactory") connectionFactory: ActiveMQConnectionFactory,
        @Qualifier("activeMqMessageConverter") converter: MessageConverter,
    ): DefaultJmsListenerContainerFactory = DefaultJmsListenerContainerFactory().apply {
        setConnectionFactory(connectionFactory)
        setMessageConverter(converter)
        setSessionAcknowledgeMode(Session.CLIENT_ACKNOWLEDGE)
        setConcurrency("1-3")
    }
}
