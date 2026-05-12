package com.hereo.backend.config

import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.scheduling.TaskScheduler
import org.springframework.scheduling.annotation.EnableAsync
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor
import org.springframework.scheduling.concurrent.ThreadPoolTaskScheduler
import java.util.concurrent.Executor

@Configuration
@EnableAsync
class AsyncConfiguration {

    /** Baseline raw CSI S3 Part 업로드 전용 executor */
    @Bean("baselineS3Executor")
    fun baselineS3Executor(): Executor = ThreadPoolTaskExecutor().apply {
        corePoolSize = 4
        maxPoolSize = 8
        queueCapacity = 64
        setThreadNamePrefix("baseline-s3-")
        initialize()
    }

    /**
     * MQTT 메시지 핸들러 전용 스레드풀 (C2 병목 해결)
     * 기존: Paho 단일 콜백 스레드에서 직렬 처리 → 메시지 큐 지연
     * 개선: 콜백 스레드는 수신만, 실제 처리는 이 풀에서 병렬 실행
     */
    @Bean("mqttHandlerExecutor")
    fun mqttHandlerExecutor(): Executor = ThreadPoolTaskExecutor().apply {
        corePoolSize = 8
        maxPoolSize = 16
        queueCapacity = 500
        setThreadNamePrefix("mqtt-handler-")
        initialize()
    }

    /**
     * 브로드캐스트·스냅샷 스케줄러 전용 스레드풀 (B3 병목 해결)
     * BuildingLiveBroadcaster, FireBuildingsBroadcaster, IncidentSnapshotScheduler
     * 독립 실행으로 상호 블록킹 제거
     */
    @Bean
    fun taskScheduler(): TaskScheduler = ThreadPoolTaskScheduler().apply {
        poolSize = 4
        setThreadNamePrefix("broadcast-scheduler-")
        initialize()
    }
}
