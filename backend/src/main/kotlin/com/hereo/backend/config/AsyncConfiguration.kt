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
     * 브로드캐스트·스냅샷 스케줄러 전용 스레드풀
     * 기본 Spring Scheduler(단일 스레드)를 대체한다.
     * BuildingLiveBroadcaster(500ms), FireBuildingsBroadcaster(500ms),
     * IncidentSnapshotScheduler(10s)가 독립적으로 실행되도록 한다.
     */
    @Bean
    fun taskScheduler(): TaskScheduler = ThreadPoolTaskScheduler().apply {
        poolSize = 4
        setThreadNamePrefix("broadcast-scheduler-")
        initialize()
    }
}
