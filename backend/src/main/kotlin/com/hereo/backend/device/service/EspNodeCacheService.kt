package com.hereo.backend.device.service

import com.hereo.backend.entity.EspNode
import com.hereo.backend.repository.EspNodeRepository
import org.springframework.cache.annotation.Cacheable
import org.springframework.stereotype.Service

@Service
class EspNodeCacheService(
    private val espNodeRepository: EspNodeRepository,
) {
    /**
     * 홈의 전체 ESP 노드 목록을 캐싱한다.
     * TTL 5분 — ESP 노드는 설치 후 거의 바뀌지 않는 정적 데이터.
     *
     * 기존: MQTT 메시지마다 DB 쿼리 (초당 수백 쿼리)
     * 개선: 첫 요청만 DB 조회, 이후 메모리에서 즉시 반환
     */
    @Cacheable("espNodes", key = "#homeId")
    fun getByHomeId(homeId: String): List<EspNode> =
        espNodeRepository.findAllByHomeId(homeId)
}
