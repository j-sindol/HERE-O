package com.hereo.backend.building.service

import com.hereo.backend.building.dto.BuildingSearchItem
import com.hereo.backend.building.dto.CreateBuildingRequest
import com.hereo.backend.building.dto.CreateBuildingResponse
import com.hereo.backend.building.exception.BuildingErrorCode
import com.hereo.backend.common.dto.PageResponse
import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.common.exception.CommonErrorCode
import com.hereo.backend.entity.Building
import com.hereo.backend.entity.Floor
import com.hereo.backend.entity.Home
import com.hereo.backend.repository.BuildingRepository
import com.hereo.backend.repository.FloorRepository
import com.hereo.backend.repository.HomeRepository
import com.hereo.backend.repository.IncidentRepository
import org.springframework.data.domain.PageRequest
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.time.OffsetDateTime

@Service
class BuildingService(
    private val buildingRepository: BuildingRepository,
    private val floorRepository: FloorRepository,
    private val homeRepository: HomeRepository,
    private val incidentRepository: IncidentRepository,
) {

    @Transactional
    fun create(request: CreateBuildingRequest): CreateBuildingResponse {
        val floorNumbers = request.floors.map { it.floorNumber }
        if (floorNumbers.distinct().size != floorNumbers.size) {
            throw BusinessException(BuildingErrorCode.DUPLICATE_FLOOR_NUMBER)
        }

        val saved = buildingRepository.save(
            Building(
                name = request.name,
                address = request.address,
                floorCount = request.floors.size,
            )
        )
        val buildingId = saved.buildingId!!

        val floors = request.floors.map { spec ->
            Floor(buildingId = buildingId, floorNumber = spec.floorNumber)
        }
        val homes = request.floors.flatMap { spec ->
            (1..spec.homeCount).map { seq ->
                Home(
                    homeId = "HOME-%d-%02d%02d".format(buildingId, spec.floorNumber, seq),
                    buildingId = buildingId,
                    floorNumber = spec.floorNumber,
                    homeSeq = seq,
                    homeNumber = "%d%02d호".format(spec.floorNumber, seq),
                )
            }
        }

        floorRepository.saveAll(floors)
        homeRepository.saveAll(homes)

        return CreateBuildingResponse(
            buildingId = buildingId,
            name = saved.name,
            address = saved.address,
            floorCount = saved.floorCount,
            totalHomeCount = homes.size,
            createdAt = saved.createdAt!!,
        )
    }

    @Transactional
    fun softDelete(buildingId: Long) {
        val building = buildingRepository.findByBuildingIdAndDeletedAtIsNull(buildingId)
            ?: throw BusinessException(BuildingErrorCode.BUILDING_NOT_FOUND)
        building.deletedAt = OffsetDateTime.now()
    }

    @Transactional(readOnly = true)
    fun search(query: String?, pageNumber: Int, pageSize: Int): PageResponse<BuildingSearchItem> {
        if (pageNumber < 0 || pageSize !in 1..MAX_PAGE_SIZE) {
            throw BusinessException(
                CommonErrorCode.INVALID_REQUEST,
                "page는 0 이상, size는 1~$MAX_PAGE_SIZE 사이여야 합니다.",
            )
        }
        val pageable = PageRequest.of(pageNumber, pageSize)
        val page = buildingRepository.searchActive(query?.takeIf { it.isNotBlank() }, pageable)
        val ids = page.content.mapNotNull { it.buildingId }
        val activeIds: Set<Long> =
            if (ids.isEmpty()) emptySet()
            else incidentRepository.findActiveBuildingIdsIn(ids).toSet()

        return PageResponse.from(page) { b ->
            BuildingSearchItem(
                buildingId = b.buildingId!!,
                name = b.name,
                address = b.address,
                floorCount = b.floorCount,
                hasActiveIncident = b.buildingId in activeIds,
            )
        }
    }

    companion object {
        private const val MAX_PAGE_SIZE = 100
    }
}
