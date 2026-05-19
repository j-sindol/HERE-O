package com.hereo.backend.floorplan.messaging

import com.hereo.backend.entity.FloorPlan
import com.hereo.backend.repository.FloorPlanMongoRepository
import com.hereo.backend.repository.FloorPlanRepository
import com.hereo.backend.stomp.dto.FloorPlanOcrUpdated
import com.hereo.backend.stomp.dto.StompEnvelope
import org.slf4j.LoggerFactory
import org.springframework.messaging.simp.SimpMessagingTemplate
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import org.springframework.transaction.support.TransactionSynchronization
import org.springframework.transaction.support.TransactionSynchronizationManager
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Service
class OcrResultService(
    private val floorPlanRepository: FloorPlanRepository,
    private val floorPlanMongoRepository: FloorPlanMongoRepository,
    private val messagingTemplate: SimpMessagingTemplate,
) {
    private val log = LoggerFactory.getLogger(OcrResultService::class.java)

    @Transactional
    fun handle(message: OcrResultMessage) {
        val floorPlan = floorPlanRepository.findById(message.floorPlanId).orElse(null)
        if (floorPlan == null) {
            log.warn("ocr.result floor_plan not found: floorPlanId={}", message.floorPlanId)
            return
        }
        when (message.status) {
            OcrResultMessage.Status.SUCCESS -> {
                val polygonJson = message.polygonJson ?: run {
                    log.error(
                        "ocr.result SUCCESS without polygonJson: floorPlanId={}",
                        message.floorPlanId,
                    )
                    return
                }
                // AI 5-12 합의: GPU 가 polygon JSON 을 메시지에 담아 전달 → BE 가 MongoDB 저장.
                // Sprint 7: AI 가 pixel overlay 산출하면 display_overlay_s3_key / zone_index_s3_key /
                // zone_index_map 도 동시 저장 (snake_case → camelCase 자동 매핑).
                val mongoDocId = runCatching {
                    floorPlanMongoRepository.insertOcrResult(
                        floorPlanId = floorPlan.floorPlanId!!,
                        buildingId = floorPlan.buildingId,
                        polygonJson = polygonJson,
                        displayOverlayS3Key = message.displayOverlayS3Key,
                        zoneIndexS3Key = message.zoneIndexS3Key,
                        zoneIndexMap = message.zoneIndexMap,
                    )
                }.getOrElse {
                    log.error(
                        "ocr.result MongoDB insert failed: floorPlanId={}",
                        message.floorPlanId, it,
                    )
                    return
                }
                floorPlan.ocrStatus = FloorPlan.OcrStatus.DONE
                floorPlan.mongoDocId = mongoDocId
                log.info(
                    "ocr.result SUCCESS applied: floorPlanId={}, mongoDocId={}, overlay={}, zoneIndex={}",
                    message.floorPlanId,
                    mongoDocId,
                    message.displayOverlayS3Key != null,
                    message.zoneIndexS3Key != null,
                )
            }
            OcrResultMessage.Status.FAILED -> {
                floorPlan.ocrStatus = FloorPlan.OcrStatus.FAILED
                log.error(
                    "ocr.result FAILED recorded: floorPlanId={}, code={}, message={}",
                    message.floorPlanId, message.errorCode, message.errorMessage,
                )
            }
        }

        val pushed = StompEnvelope(
            type = "FLOOR_PLAN_OCR_UPDATED",
            timestamp = OffsetDateTime.now(ZoneOffset.UTC),
            data = FloorPlanOcrUpdated(
                floorPlanId = floorPlan.floorPlanId!!,
                buildingId = floorPlan.buildingId,
                ocrStatus = floorPlan.ocrStatus.name,
                mongoDocId = floorPlan.mongoDocId,
                errorCode = message.errorCode,
                errorMessage = message.errorMessage,
            ),
        )
        // 트랜잭션 커밋 후 push — 롤백 시 FE 가 잘못된 DONE 을 받지 않도록.
        registerAfterCommit {
            runCatching {
                messagingTemplate.convertAndSend(
                    "/topic/buildings/${floorPlan.buildingId}/floor-plans",
                    pushed,
                )
            }.onFailure {
                log.warn(
                    "floor_plan ocr STOMP push failed: floorPlanId={}, buildingId={}",
                    floorPlan.floorPlanId, floorPlan.buildingId, it,
                )
            }
        }
    }

    private fun registerAfterCommit(action: () -> Unit) {
        if (TransactionSynchronizationManager.isSynchronizationActive()) {
            TransactionSynchronizationManager.registerSynchronization(object : TransactionSynchronization {
                override fun afterCommit() = action()
            })
        } else {
            action()
        }
    }
}
