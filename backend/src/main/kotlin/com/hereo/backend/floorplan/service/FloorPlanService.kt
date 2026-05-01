package com.hereo.backend.floorplan.service

import com.hereo.backend.building.exception.BuildingErrorCode
import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.config.AwsS3Properties
import com.hereo.backend.entity.FloorPlan
import com.hereo.backend.floorplan.dto.PresignedUrlRequest
import com.hereo.backend.floorplan.dto.PresignedUrlResponse
import com.hereo.backend.repository.BuildingRepository
import com.hereo.backend.repository.FloorPlanRepository
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import software.amazon.awssdk.services.s3.presigner.S3Presigner
import java.time.Duration

@Service
class FloorPlanService(
    private val buildingRepository: BuildingRepository,
    private val floorPlanRepository: FloorPlanRepository,
    private val s3Presigner: S3Presigner,
    private val awsS3Properties: AwsS3Properties,
) {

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

    private fun extractExtension(fileName: String): String =
        fileName.substringAfterLast('.', missingDelimiterValue = "bin").lowercase()

    private fun planRefOf(plan: FloorPlan): String =
        when (plan.category) {
            FloorPlan.Category.FLOOR -> "FP-${plan.buildingId}-${plan.typeCode}"
            FloorPlan.Category.HOME -> "HP-${plan.buildingId}-${plan.typeCode}"
        }
}
