package com.hereo.backend.config

import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.scheduling.annotation.EnableAsync
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor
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
}
