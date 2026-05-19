package com.hereo.backend.floorplan.service

import com.hereo.backend.building.exception.BuildingErrorCode
import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.common.exception.CommonErrorCode
import com.hereo.backend.config.AwsS3Properties
import com.hereo.backend.entity.FloorPlan
import com.hereo.backend.entity.FloorId
import com.hereo.backend.floorplan.dto.CommitFloorPlanRequest
import com.hereo.backend.floorplan.dto.CommitFloorPlanResponse
import com.hereo.backend.floorplan.dto.FloorPlanResponse
import com.hereo.backend.floorplan.dto.PatchHomePlanRequest
import com.hereo.backend.floorplan.dto.PatchHomePlanResponse
import com.hereo.backend.floorplan.dto.PresignedUrlRequest
import com.hereo.backend.floorplan.dto.PresignedUrlResponse
import com.hereo.backend.floorplan.exception.FloorPlanErrorCode
import com.hereo.backend.floorplan.messaging.OcrRequestMessage
import com.hereo.backend.floorplan.messaging.OcrRequestDispatcher
import com.hereo.backend.repository.BuildingRepository
import com.hereo.backend.repository.FloorPlanMongoRepository
import com.hereo.backend.repository.FloorPlanRepository
import com.hereo.backend.repository.FloorRepository
import com.hereo.backend.repository.HomeRepository
import com.hereo.backend.repository.IncidentRepository
import kotlin.jvm.optionals.getOrNull
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import org.springframework.transaction.support.TransactionSynchronization
import org.springframework.transaction.support.TransactionSynchronizationManager
import software.amazon.awssdk.services.s3.presigner.S3Presigner
import java.net.URI
import java.time.Duration
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Service
class FloorPlanService(
    private val buildingRepository: BuildingRepository,
    private val floorPlanRepository: FloorPlanRepository,
    private val floorPlanMongoRepository: FloorPlanMongoRepository,
    private val floorRepository: FloorRepository,
    private val homeRepository: HomeRepository,
    private val incidentRepository: IncidentRepository,
    private val s3Presigner: S3Presigner,
    private val awsS3Properties: AwsS3Properties,
    private val ocrRequestDispatcher: OcrRequestDispatcher,
) {
    private val log = LoggerFactory.getLogger(FloorPlanService::class.java)

    @Transactional
    fun issuePresignedUrl(request: PresignedUrlRequest): PresignedUrlResponse {
        buildingRepository.findByBuildingIdAndDeletedAtIsNull(request.buildingId)
            ?: throw BusinessException(BuildingErrorCode.BUILDING_NOT_FOUND)

        val existing = floorPlanRepository.findByBuildingIdAndCategoryAndTypeCode(
            request.buildingId, request.category, request.typeCode
        )
        val plan = existing?.also {
            it.ocrStatus = FloorPlan.OcrStatus.PENDING_UPLOAD
            it.mongoDocId = null
        } ?: FloorPlan(
            buildingId = request.buildingId,
            category = request.category,
            typeCode = request.typeCode,
            s3ImageKey = "pending",
            ocrStatus = FloorPlan.OcrStatus.PENDING_UPLOAD,
        )

        val saved = floorPlanRepository.saveAndFlush(plan)
        val planId = saved.floorPlanId!!
        val ext = extractExtension(request.fileName)
        val s3Key = "floor_plans/$planId/plan.$ext"
        saved.s3ImageKey = s3Key

        val expirySeconds = awsS3Properties.s3.presignedPutExpirySeconds
        val presignedUrl = s3Presigner.presignPutObject { presign ->
            presign.signatureDuration(Duration.ofSeconds(expirySeconds))
                .putObjectRequest { put ->
                    put.bucket(awsS3Properties.s3.bucket)
                        .key(s3Key)
                        .contentType(request.contentType)
                }
        }.url().toString()

        return PresignedUrlResponse(
            floorPlanId = planId,
            planRef = planRefOf(saved),
            presignedUrl = presignedUrl,
            s3Key = s3Key,
            expiresIn = expirySeconds,
        )
    }

    @Transactional
    fun commit(floorPlanId: Long, request: CommitFloorPlanRequest): CommitFloorPlanResponse {
        val plan = floorPlanRepository.findById(floorPlanId).orElseThrow {
            BusinessException(FloorPlanErrorCode.FLOOR_PLAN_NOT_FOUND)
        }
        // FE 가 PUT 한 URL 의 path 부분이 발급된 s3Key 와 정확히 일치하는지 검증.
        // substring 매칭은 실수/위조 검출이 약하므로 host + key 모두 일치 요구.
        val expectedKey = plan.s3ImageKey
        val expectedHost = "${awsS3Properties.s3.bucket}.s3.${awsS3Properties.region}.amazonaws.com"
        val urlWithoutQuery = request.imageUrl.substringBefore('?')
        val parsed = runCatching { URI(urlWithoutQuery) }.getOrNull()
        val urlHost = parsed?.host
        val urlPath = parsed?.path?.trimStart('/')
        if (urlHost != expectedHost || urlPath != expectedKey) {
            throw BusinessException(
                CommonErrorCode.INVALID_REQUEST,
                "imageUrl이 발급된 s3 key와 일치하지 않습니다.",
            )
        }

        // Sprint 6: HOME 카테고리는 OCR 우회. 업로드된 이미지를 그대로 노출하므로 polygon 산출 불필요.
        // (추후 AI 전처리 이미지 도입 시 OCR 흐름 복원 — docs/sprint6-home-plan-preprocessed-image-handoff.md 참고)
        if (plan.category == FloorPlan.Category.HOME) {
            plan.ocrStatus = FloorPlan.OcrStatus.DONE
            return CommitFloorPlanResponse(
                floorPlanId = plan.floorPlanId!!,
                planRef = planRefOf(plan),
                ocrStatus = plan.ocrStatus.name,
            )
        }

        plan.ocrStatus = FloorPlan.OcrStatus.PROCESSING

        val s3ImageUrl = s3Presigner.presignGetObject { presign ->
            presign.signatureDuration(Duration.ofSeconds(awsS3Properties.s3.presignedGetExpirySeconds))
                .getObjectRequest { get ->
                    get.bucket(awsS3Properties.s3.bucket).key(plan.s3ImageKey)
                }
        }.url().toString()

        val message = OcrRequestMessage(
            floorPlanId = plan.floorPlanId!!,
            buildingId = plan.buildingId,
            category = plan.category.name,
            s3ImageKey = plan.s3ImageKey,
            s3ImageUrl = s3ImageUrl,
            requestedAt = OffsetDateTime.now(ZoneOffset.UTC),
        )
        TransactionSynchronizationManager.registerSynchronization(
            object : TransactionSynchronization {
                override fun afterCommit() {
                    ocrRequestDispatcher.dispatch(message)
                }
            }
        )

        return CommitFloorPlanResponse(
            floorPlanId = plan.floorPlanId!!,
            planRef = planRefOf(plan),
            ocrStatus = plan.ocrStatus.name,
        )
    }

    @Transactional(readOnly = true)
    fun get(floorPlanId: Long): FloorPlanResponse {
        val plan = floorPlanRepository.findById(floorPlanId).orElseThrow {
            BusinessException(FloorPlanErrorCode.FLOOR_PLAN_NOT_FOUND)
        }
        val s3GetUrl = presignedGet(plan.s3ImageKey)

        // Sprint 6: HOME 카테고리는 polygon 없이 이미지만 사용 (OCR 우회).
        // Sprint 7: FLOOR 카테고리는 polygon + pixel overlay 자산(presigned URL + zone_index_map) 동반 노출.
        val isHome = plan.category == FloorPlan.Category.HOME
        val assets = if (
            !isHome &&
            plan.ocrStatus == FloorPlan.OcrStatus.DONE &&
            plan.mongoDocId != null
        ) {
            floorPlanMongoRepository.findAssetsByDocId(plan.mongoDocId!!)
        } else null

        return FloorPlanResponse(
            floorPlanId = plan.floorPlanId!!,
            buildingId = plan.buildingId,
            category = plan.category.name,
            typeCode = plan.typeCode,
            planRef = planRefOf(plan),
            ocrStatus = plan.ocrStatus.name,
            s3ImageUrl = s3GetUrl,
            polygonJson = assets?.polygonJson,
            displayOverlayUrl = presignedGetOrNull(assets?.displayOverlayS3Key),
            zoneIndexUrl = presignedGetOrNull(assets?.zoneIndexS3Key),
            zoneIndexMap = assets?.zoneIndexMap,
            createdAt = plan.createdAt!!,
            updatedAt = plan.updatedAt!!,
        )
    }

    private fun presignedGet(s3Key: String): String =
        s3Presigner.presignGetObject { presign ->
            presign.signatureDuration(Duration.ofSeconds(awsS3Properties.s3.presignedGetExpirySeconds))
                .getObjectRequest { get ->
                    get.bucket(awsS3Properties.s3.bucket).key(s3Key)
                }
        }.url().toString()

    private fun presignedGetOrNull(s3Key: String?): String? {
        if (s3Key.isNullOrBlank() || s3Key == "pending") return null
        return presignedGet(s3Key)
    }

    @Transactional
    fun mapFloorPlanToFloor(buildingId: Long, floorNumber: Int, floorPlanId: Long) {
        val floor = floorRepository.findById(FloorId(buildingId, floorNumber)).orElseThrow {
            BusinessException(FloorPlanErrorCode.FLOOR_NOT_FOUND)
        }
        val plan = floorPlanRepository.findById(floorPlanId).orElseThrow {
            BusinessException(FloorPlanErrorCode.FLOOR_PLAN_NOT_FOUND)
        }
        if (plan.buildingId != buildingId) {
            throw BusinessException(FloorPlanErrorCode.FLOOR_PLAN_BUILDING_MISMATCH)
        }
        if (plan.category != FloorPlan.Category.FLOOR) {
            throw BusinessException(FloorPlanErrorCode.INVALID_FLOOR_PLAN_CATEGORY)
        }
        floor.floorPlanId = plan.floorPlanId
    }

    @Transactional
    fun patchHomePlan(homeId: String, request: PatchHomePlanRequest): PatchHomePlanResponse {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(FloorPlanErrorCode.HOME_NOT_FOUND)

        if (request.floorPlanId != null) {
            val plan = floorPlanRepository.findById(request.floorPlanId).orElseThrow {
                BusinessException(FloorPlanErrorCode.FLOOR_PLAN_NOT_FOUND)
            }
            if (plan.buildingId != home.buildingId) {
                throw BusinessException(FloorPlanErrorCode.FLOOR_PLAN_BUILDING_MISMATCH)
            }
            if (plan.category != FloorPlan.Category.HOME) {
                throw BusinessException(FloorPlanErrorCode.INVALID_FLOOR_PLAN_CATEGORY)
            }
            home.homePlanId = plan.floorPlanId
        }

        if (request.zoneId != null) {
            home.floorPlanZoneId = request.zoneId
        }

        val homePlanRef = home.homePlanId?.let { id ->
            floorPlanRepository.findById(id).getOrNull()?.let { planRefOf(it) }
        }
        return PatchHomePlanResponse(
            homeId = home.homeId,
            homePlanRef = homePlanRef,
            floorPlanZoneId = home.floorPlanZoneId,
        )
    }

    @Transactional
    fun clearHomePlan(homeId: String) {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(FloorPlanErrorCode.HOME_NOT_FOUND)
        // 활성 이벤트 진행 중에 도면 해제하면 occupancy snapshot 에 zone 정보 없이 저장됨 → 차단
        val hasActiveIncident = incidentRepository
            .findActiveBuildingIdsIn(listOf(home.buildingId)).isNotEmpty()
        if (hasActiveIncident) {
            throw BusinessException(
                CommonErrorCode.INVALID_REQUEST,
                "활성 이벤트가 진행 중인 세대의 도면 매핑을 해제할 수 없습니다.",
            )
        }
        home.homePlanId = null
        home.floorPlanZoneId = null
        log.info("home plan cleared: homeId={}, buildingId={}", homeId, home.buildingId)
    }

    private fun extractExtension(fileName: String): String =
        fileName.substringAfterLast('.', missingDelimiterValue = "bin").lowercase()

    private fun planRefOf(plan: FloorPlan): String =
        when (plan.category) {
            FloorPlan.Category.FLOOR -> "FP-${plan.buildingId}-${plan.typeCode}"
            FloorPlan.Category.HOME -> "HP-${plan.buildingId}-${plan.typeCode}"
        }
}
