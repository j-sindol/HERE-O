package com.hereo.backend.building.service

import com.hereo.backend.building.dto.CreateBuildingRequest
import com.hereo.backend.building.dto.CreateBuildingResponse
import com.hereo.backend.building.exception.BuildingErrorCode
import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.entity.Building
import com.hereo.backend.entity.Floor
import com.hereo.backend.entity.Home
import com.hereo.backend.repository.BuildingRepository
import com.hereo.backend.repository.FloorRepository
import com.hereo.backend.repository.HomeRepository
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.time.OffsetDateTime

@Service
class BuildingService(
    private val buildingRepository: BuildingRepository,
    private val floorRepository: FloorRepository,
    private val homeRepository: HomeRepository,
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
}
