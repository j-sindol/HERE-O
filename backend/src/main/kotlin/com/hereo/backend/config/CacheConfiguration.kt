package com.hereo.backend.config

import com.github.benmanes.caffeine.cache.Caffeine
import org.springframework.cache.CacheManager
import org.springframework.cache.annotation.EnableCaching
import org.springframework.cache.caffeine.CaffeineCacheManager
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import java.util.concurrent.TimeUnit

@Configuration
@EnableCaching
class CacheConfiguration {

    @Bean
    fun cacheManager(): CacheManager {
        val manager = CaffeineCacheManager()

        // 캐시별 TTL 개별 설정
        // espNodes: ESP 좌표는 설치 후 거의 안 바뀜 (5분)
        manager.registerCustomCache("espNodes", espNodeCache())
        // homesByBuilding: 홈 목록, 브로드캐스터 500ms 반복 조회 제거 (30초)
        manager.registerCustomCache("homesByBuilding", homesCache())
        // buildingsById: 빌딩 정보, 500ms 반복 조회 제거 (60초)
        manager.registerCustomCache("buildingsById", buildingCache())

        return manager
    }

    private fun espNodeCache() = Caffeine.newBuilder()
        .expireAfterWrite(5, TimeUnit.MINUTES)
        .maximumSize(50_000)
        .recordStats()
        .build<Any, Any>()

    private fun homesCache() = Caffeine.newBuilder()
        .expireAfterWrite(30, TimeUnit.SECONDS)
        .maximumSize(5_000)
        .recordStats()
        .build<Any, Any>()

    private fun buildingCache() = Caffeine.newBuilder()
        .expireAfterWrite(60, TimeUnit.SECONDS)
        .maximumSize(1_000)
        .recordStats()
        .build<Any, Any>()
}
