package com.hereo.backend.baseline.messaging

import com.fasterxml.jackson.core.type.TypeReference
import com.fasterxml.jackson.databind.ObjectMapper
import com.hereo.backend.device.messaging.ControlBaselinePublisher
import com.hereo.backend.entity.Baseline
import com.hereo.backend.repository.BaselineRepository
import com.hereo.backend.repository.HomeRepository
import org.bson.Document
import org.slf4j.LoggerFactory
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.dao.DataIntegrityViolationException
import org.springframework.data.mongodb.core.MongoTemplate
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional

@Service
class BaselineResultService(
    private val baselineRepository: BaselineRepository,
    private val homeRepository: HomeRepository,
    private val mongoTemplate: MongoTemplate,
    private val controlBaselinePublisher: ControlBaselinePublisher,
    @Qualifier("mongoObjectMapper") private val mongoMapper: ObjectMapper,
) {
    private val log = LoggerFactory.getLogger(BaselineResultService::class.java)

    @Transactional
    fun handle(message: BaselineResultMessage) {
        if (baselineRepository.existsBySessionId(message.sessionId)) {
            log.info("baseline.result duplicate ignored: sessionId={}", message.sessionId)
            return
        }
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(message.homeId)
        if (home == null) {
            log.warn("baseline.result home not found: homeId={}, sessionId={}", message.homeId, message.sessionId)
            return
        }
        val nextVersion = (baselineRepository
            .findFirstByHomeIdOrderByBaselineVersionDesc(message.homeId)
            ?.baselineVersion ?: 0) + 1
        val triggerReason = if (nextVersion == 1) Baseline.TriggerReason.INSTALL
                            else Baseline.TriggerReason.MANUAL_RECALIBRATION

        when (message.status) {
            BaselineResultMessage.Status.SUCCESS -> handleSuccess(message, nextVersion, triggerReason)
            BaselineResultMessage.Status.FAILED -> handleFailed(message, nextVersion, triggerReason)
        }
    }

    private fun handleSuccess(
        message: BaselineResultMessage,
        nextVersion: Int,
        triggerReason: Baseline.TriggerReason,
    ) {
        val rawPayload = message.baseline ?: run {
            log.error(
                "baseline.result SUCCESS without baseline payload: sessionId={}, homeId={}",
                message.sessionId, message.homeId,
            )
            return
        }
        // 서버가 단조증가 version 부여 (GPU 측 version 무시). data class 불변성 유지를 위해 copy 사용.
        val adjustedPayload = rawPayload.copy(baselineVersion = nextVersion)

        val map = mongoMapper.convertValue(adjustedPayload, object : TypeReference<Map<String, Any?>>() {})
        val doc = Document(map)
        val mongoDocId = runCatching { mongoTemplate.insert(doc, COLLECTION_BASELINE_VALUES) }
            .map { it.getObjectId("_id").toHexString() }
            .getOrElse {
                log.error(
                    "baseline_values mongo insert failed: sessionId={}, homeId={}",
                    message.sessionId, message.homeId, it,
                )
                throw it
            }

        baselineRepository
            .findAllByHomeIdAndStatus(message.homeId, Baseline.Status.ACTIVE)
            .forEach { it.status = Baseline.Status.SUPERSEDED }

        try {
            baselineRepository.saveAndFlush(
                Baseline(
                    homeId = message.homeId,
                    baselineVersion = nextVersion,
                    sessionId = message.sessionId,
                    triggerReason = triggerReason,
                    status = Baseline.Status.ACTIVE,
                    nLinks = adjustedPayload.nLinks,
                    nSubcarriers = adjustedPayload.nSubcarriers,
                    nModes = adjustedPayload.nModes,
                    varianceExplained = adjustedPayload.varianceExplained,
                    baselineEigenvalueCount = adjustedPayload.baselineEigenvalueCount,
                    mongoDocId = mongoDocId,
                    calibratedAt = adjustedPayload.calibratedAt,
                )
            )
        } catch (e: DataIntegrityViolationException) {
            // V4 partial unique index (home_id) WHERE status='ACTIVE' 위반.
            // 동시 두 baseline.result 가 도착했을 때 경합에서 진 쪽이 여기로 옴 → 조용히 무시.
            log.info(
                "baseline ACTIVE concurrent insert lost race, dropping: homeId={}, sessionId={}",
                message.homeId, message.sessionId, e,
            )
            return
        }

        val published = controlBaselinePublisher.publish(message.homeId, adjustedPayload)
        if (!published) {
            // RPi 는 retained 미수신 시 다음 재발행 또는 관리자 재트리거 필요. 자동 재시도 X (spec §1.6)
            log.warn(
                "control/baseline retained publish failed: homeId={}, version={}, sessionId={}",
                message.homeId, nextVersion, message.sessionId,
            )
        }
        log.info(
            "baseline.result SUCCESS applied: homeId={}, version={}, sessionId={}, mongoDocId={}",
            message.homeId, nextVersion, message.sessionId, mongoDocId,
        )
    }

    private fun handleFailed(
        message: BaselineResultMessage,
        nextVersion: Int,
        triggerReason: Baseline.TriggerReason,
    ) {
        baselineRepository.save(
            Baseline(
                homeId = message.homeId,
                baselineVersion = nextVersion,
                sessionId = message.sessionId,
                triggerReason = triggerReason,
                status = Baseline.Status.FAILED,
                nLinks = 0,
                nSubcarriers = 0,
                nModes = 0,
                varianceExplained = null,
                baselineEigenvalueCount = null,
                mongoDocId = null,
                calibratedAt = message.computedAt,
            )
        )
        log.error(
            "baseline.result FAILED recorded: homeId={}, version={}, sessionId={}, code={}, message={}",
            message.homeId, nextVersion, message.sessionId,
            message.errorCode, message.errorMessage,
        )
    }

    companion object {
        private const val COLLECTION_BASELINE_VALUES = "baseline_values"
    }
}
