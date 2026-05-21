package com.hereo.backend.config

import jakarta.annotation.PreDestroy
import org.eclipse.paho.client.mqttv3.MqttClient
import org.eclipse.paho.client.mqttv3.MqttConnectOptions
import org.eclipse.paho.client.mqttv3.MqttException
import org.eclipse.paho.client.mqttv3.persist.MemoryPersistence
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Value
import org.springframework.boot.context.properties.EnableConfigurationProperties
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.context.annotation.Profile
import java.io.ByteArrayInputStream
import java.security.KeyFactory
import java.security.KeyStore
import java.security.cert.CertificateFactory
import java.security.spec.PKCS8EncodedKeySpec
import java.util.Base64
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory

@Configuration
@Profile("cloud")
@EnableConfigurationProperties(MqttProperties::class)
class IoTCoreMqttConfiguration(private val props: MqttProperties) {

    private val log = LoggerFactory.getLogger(IoTCoreMqttConfiguration::class.java)
    private var managedClient: MqttClient? = null

    // Base64 인코딩된 인증서/키 — ECS 환경변수로 주입
    @Value("\${iot.cert-b64}") private lateinit var certB64: String
    @Value("\${iot.key-b64}") private lateinit var keyB64: String
    @Value("\${iot.ca-b64}") private lateinit var caB64: String

    @Bean
    fun mqttClient(): MqttClient {
        val brokerUrl = "ssl://${props.host}:${props.port}"
        val client = MqttClient(brokerUrl, props.clientId, MemoryPersistence())
        val options = MqttConnectOptions().apply {
            isAutomaticReconnect = props.automaticReconnect
            isCleanSession = true
            connectionTimeout = props.connectionTimeoutSeconds
            keepAliveInterval = props.keepAliveSeconds
            maxInflight = 200
            socketFactory = buildSslContext().socketFactory
        }
        try {
            client.connect(options)
            log.info("AWS IoT Core connected: {}", brokerUrl)
        } catch (e: MqttException) {
            log.warn("IoT Core connection failed (auto-reconnect will retry): {}", e.message)
        }
        managedClient = client
        return client
    }

    private fun buildSslContext(): SSLContext {
        val decode = { b64: String -> Base64.getDecoder().decode(b64.trim()) }

        // CA 인증서 (Amazon Root CA)
        val caFactory = CertificateFactory.getInstance("X.509")
        val caCert = caFactory.generateCertificate(ByteArrayInputStream(decode(caB64)))
        val trustStore = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null)
            setCertificateEntry("ca", caCert)
        }
        val tmf = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply {
            init(trustStore)
        }

        // 클라이언트 인증서
        val clientCert = caFactory.generateCertificate(ByteArrayInputStream(decode(certB64)))

        // 클라이언트 프라이빗 키 (PKCS8)
        val keyBytes = decode(keyB64)
        val privateKey = KeyFactory.getInstance("RSA")
            .generatePrivate(PKCS8EncodedKeySpec(keyBytes))

        val keyStore = KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null)
            setKeyEntry("client", privateKey, CharArray(0), arrayOf(clientCert))
        }
        val kmf = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply {
            init(keyStore, CharArray(0))
        }

        return SSLContext.getInstance("TLSv1.2").apply {
            init(kmf.keyManagers, tmf.trustManagers, null)
        }
    }

    @PreDestroy
    fun shutdown() {
        val client = managedClient ?: return
        try {
            if (client.isConnected) client.disconnect()
            client.close()
            log.info("IoT Core MQTT disconnected on shutdown")
        } catch (e: MqttException) {
            log.warn("IoT Core shutdown error: {}", e.message)
        }
    }
}
