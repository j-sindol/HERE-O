package com.hereo.backend.device.service

import com.hereo.backend.entity.Home
import com.hereo.backend.repository.HomeRepository
import org.springframework.cache.annotation.Cacheable
import org.springframework.stereotype.Service

@Service
class HomeCacheService(
    private val homeRepository: HomeRepository,
) {
    /**
     * 빌딩의 홈 목록을 캐싱한다. TTL 30초.
     * 홈 목록은 디바이스 등록 후 거의 바뀌지 않는 정적 데이터.
     * BuildingLiveBroadcaster·FireBuildingsBroadcaster가
     * 500ms마다 반복 조회하는 것을 제거한다.
     */
    @Cacheable("homesByBuilding", key = "#buildingId")
    fun getByBuildingId(buildingId: Long): List<Home> =
        homeRepository.findAllByBuildingIdAndDeletedAtIsNullOrderByFloorNumberAscHomeSeqAsc(buildingId)
}
