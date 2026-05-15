package com.hereo.backend.building.service

import com.hereo.backend.entity.Building
import com.hereo.backend.repository.BuildingRepository
import org.springframework.cache.annotation.Cacheable
import org.springframework.stereotype.Service

@Service
class BuildingCacheService(
    private val buildingRepository: BuildingRepository,
) {
    /**
     * 빌딩 정보를 캐싱한다. TTL 60초.
     * 빌딩명·주소는 거의 바뀌지 않는 정적 데이터.
     * FireBuildingsBroadcaster가 500ms마다 반복 조회하는 것을 제거한다.
     */
    @Cacheable("buildingsById", key = "#buildingId")
    fun getById(buildingId: Long): Building? =
        buildingRepository.findByBuildingIdAndDeletedAtIsNull(buildingId)
}
