package com.hereo.backend.building.service

import com.hereo.backend.building.dto.BuildingDetailResponse
import com.hereo.backend.building.dto.BuildingSearchItem
import com.hereo.backend.building.dto.CreateBuildingRequest
import com.hereo.backend.building.dto.CreateBuildingResponse
import com.hereo.backend.building.exception.BuildingErrorCode
import com.hereo.backend.common.dto.PageResponse
import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.common.exception.CommonErrorCode
import com.hereo.backend.config.AwsS3Properties
import com.hereo.backend.entity.Building
import com.hereo.backend.entity.Floor
import com.hereo.backend.entity.FloorPlan
import com.hereo.backend.entity.Home
import com.hereo.backend.entity.Incident
import com.hereo.backend.repository.BuildingRepository
import com.hereo.backend.repository.EspNodeRepository
import com.hereo.backend.repository.FireSensorRepository
import com.hereo.backend.repository.FloorPlanMongoRepository
import com.hereo.backend.repository.FloorPlanRepository
import com.hereo.backend.repository.FloorRepository
import com.hereo.backend.repository.HomeRepository
import com.hereo.backend.repository.IncidentRepository
import com.hereo.backend.repository.RpiDeviceRepository
import org.springframework.data.domain.PageRequest
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import software.amazon.awssdk.services.s3.presigner.S3Presigner
import java.time.Duration
import java.time.OffsetDateTime

@Service
class BuildingService(
    private val buildingRepository: BuildingRepository,
    private val floorRepository: FloorRepository,
    private val homeRepository: HomeRepository,
    private val incidentRepository: IncidentRepository,
    private val espNodeRepository: EspNodeRepository,
    private val rpiDeviceRepository: RpiDeviceRepository,
    private val fireSensorRepository: FireSensorRepository,
    private val floorPlanRepository: FloorPlanRepository,
    private val floorPlanMongoRepository: FloorPlanMongoRepository,
    private val s3Presigner: S3Presigner,
    private val awsS3Properties: AwsS3Properties,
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

    @Transactional(readOnly = true)
    fun getDetail(buildingId: Long): BuildingDetailResponse {
        val building = buildingRepository.findByBuildingIdAndDeletedAtIsNull(buildingId)
            ?: throw BusinessException(BuildingErrorCode.BUILDING_NOT_FOUND)

        val floors = floorRepository.findAllByBuildingIdOrderByFloorNumberAsc(buildingId)
        val homes = homeRepository
            .findAllByBuildingIdAndDeletedAtIsNullOrderByFloorNumberAscHomeSeqAsc(buildingId)
        val homeIds = homes.map { it.homeId }
        val espNodes = if (homeIds.isEmpty()) emptyList()
                       else espNodeRepository.findAllByHomeIdIn(homeIds)
        val rpis = if (homeIds.isEmpty()) emptyList()
                   else rpiDeviceRepository.findAllByHomeIdIn(homeIds)
        val fireSensors = if (homeIds.isEmpty()) emptyList()
                          else fireSensorRepository.findAllByHomeIdIn(homeIds)
        val plans = floorPlanRepository.findAllByBuildingId(buildingId)

        val plansById: Map<Long, FloorPlan> = plans.mapNotNull { p ->
            p.floorPlanId?.let { it to p }
        }.toMap()
        val espByHomeId = espNodes.groupBy { it.homeId }
        val rpiByHomeId = rpis.associateBy { it.homeId }
        val fireSensorByHomeId = fireSensors.associateBy { it.homeId }
        val assetsByDocId = floorPlanMongoRepository.findAssetsByDocIds(
            plans.mapNotNull { it.takeIf { p -> p.ocrStatus == FloorPlan.OcrStatus.DONE }?.mongoDocId }
        )
        val homesByFloor = homes.groupBy { it.floorNumber }

        // 건물에 속한 모든 도면을 카테고리별로 분류 (층/세대 매핑 여부 무관)
        val floorPlansUsed = plans
            .filter { it.category == FloorPlan.Category.FLOOR }
            .associate { fp -> planRefOf(fp) to planInfoOf(fp, assetsByDocId) }
            .toMutableMap()
        val homePlansUsed = plans
            .filter { it.category == FloorPlan.Category.HOME }
            .associate { hp -> planRefOf(hp) to planInfoOf(hp, assetsByDocId) }
            .toMutableMap()

        val floorDetails = floors.map { floor ->
            val floorPlan = floor.floorPlanId?.let { plansById[it] }
            val floorPlanRef = floorPlan?.let { fp ->
                planRefOf(fp).also { ref -> floorPlansUsed[ref] = planInfoOf(fp, assetsByDocId) }
            }
            val homeDetails = (homesByFloor[floor.floorNumber] ?: emptyList()).map { home ->
                val homePlan = home.homePlanId?.let { plansById[it] }
                val homePlanRef = homePlan?.let { hp ->
                    planRefOf(hp).also { ref -> homePlansUsed[ref] = planInfoOf(hp, assetsByDocId) }
                }
                BuildingDetailResponse.HomeDetail(
                    homeId = home.homeId,
                    homeNumber = home.homeNumber,
                    homePlanRef = homePlanRef,
                    floorPlanZoneId = home.floorPlanZoneId,
                    rpi = rpiByHomeId[home.homeId]?.let {
                        BuildingDetailResponse.RpiInfo(it.rpiDeviceId)
                    },
                    fireSensor = fireSensorByHomeId[home.homeId]?.let {
                        BuildingDetailResponse.FireSensorInfo(it.serialNumber)
                    },
                    espNodes = (espByHomeId[home.homeId] ?: emptyList()).map { e ->
                        BuildingDetailResponse.EspNodeInfo(e.espNum, e.x, e.y)
                    },
                    liveState = null,
                )
            }
            BuildingDetailResponse.FloorDetail(
                floorNumber = floor.floorNumber,
                floorPlanRef = floorPlanRef,
                homes = homeDetails,
            )
        }

        val activeIncident = incidentRepository.findFirstByBuildingIdAndStatusOrderByStartedAtDesc(
            buildingId, Incident.Status.ACTIVE
        )?.let {
            BuildingDetailResponse.ActiveIncidentInfo(
                incidentId = it.incidentId!!,
                mode = it.mode.name,
                ignitionHomeId = it.originHomeId,
                startedAt = it.startedAt!!,
            )
        }

        return BuildingDetailResponse(
            buildingId = building.buildingId!!,
            name = building.name,
            address = building.address,
            floorCount = building.floorCount,
            activeIncident = activeIncident,
            floors = floorDetails,
            floorPlans = floorPlansUsed.toMap(),
            homePlans = homePlansUsed.toMap(),
        )
    }

    private fun planRefOf(plan: FloorPlan): String =
        when (plan.category) {
            FloorPlan.Category.FLOOR -> "FP-${plan.buildingId}-${plan.typeCode}"
            FloorPlan.Category.HOME -> "HP-${plan.buildingId}-${plan.typeCode}"
        }

    private fun planInfoOf(
        plan: FloorPlan,
        assetsByDocId: Map<String, FloorPlanMongoRepository.OcrAssets>,
    ): BuildingDetailResponse.FloorPlanInfo {
        // Sprint 6: HOME 카테고리는 polygon 없이 이미지만 사용. FLOOR는 기존 polygon 노출.
        val isHome = plan.category == FloorPlan.Category.HOME
        val assets = plan.mongoDocId?.let { assetsByDocId[it] }
        val polygonJson = if (isHome) null else assets?.polygonJson
        val s3ImageUrl = presignedGetOrNull(plan.s3ImageKey)
        // Sprint 7: FLOOR pixel overlay. AI 가 산출한 키가 MongoDB 에 있으면 presigned URL 로 노출.
        val displayOverlayUrl = presignedGetOrNull(assets?.displayOverlayS3Key)
        val zoneIndexUrl = presignedGetOrNull(assets?.zoneIndexS3Key)
        return BuildingDetailResponse.FloorPlanInfo(
            floorPlanId = plan.floorPlanId!!,
            category = plan.category.name,
            typeCode = plan.typeCode,
            ocrStatus = plan.ocrStatus.name,
            polygonJson = polygonJson,
            s3ImageUrl = s3ImageUrl,
            displayOverlayUrl = displayOverlayUrl,
            zoneIndexUrl = zoneIndexUrl,
            zoneIndexMap = assets?.zoneIndexMap,
        )
    }

    private fun presignedGetOrNull(s3Key: String?): String? {
        if (s3Key.isNullOrBlank() || s3Key == "pending") return null
        return s3Presigner.presignGetObject { presign ->
            presign.signatureDuration(
                Duration.ofSeconds(awsS3Properties.s3.presignedGetExpirySeconds),
            ).getObjectRequest { get ->
                get.bucket(awsS3Properties.s3.bucket).key(s3Key)
            }
        }.url().toString()
    }

    companion object {
        private const val MAX_PAGE_SIZE = 100
    }
}
