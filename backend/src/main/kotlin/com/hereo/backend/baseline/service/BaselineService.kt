package com.hereo.backend.baseline.service

import com.hereo.backend.baseline.dto.BaselineHistoryItem
import com.hereo.backend.baseline.dto.BaselineMetaResponse
import com.hereo.backend.baseline.dto.TriggerBaselineRequest
import com.hereo.backend.baseline.dto.TriggerBaselineResponse
import com.hereo.backend.baseline.exception.BaselineErrorCode
import com.hereo.backend.common.dto.PageResponse
import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.common.exception.CommonErrorCode
import com.hereo.backend.device.messaging.ControlSystemPublisher
import com.hereo.backend.entity.Baseline
import com.hereo.backend.repository.BaselineRepository
import com.hereo.backend.repository.HomeRepository
import org.slf4j.LoggerFactory
import org.springframework.data.domain.PageRequest
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.time.OffsetDateTime
import java.time.ZoneOffset
import java.util.UUID

@Service
class BaselineService(
    private val baselineRepository: BaselineRepository,
    private val homeRepository: HomeRepository,
    private val controlSystemPublisher: ControlSystemPublisher,
) {

    private val log = LoggerFactory.getLogger(BaselineService::class.java)

    @Transactional(readOnly = true)
    fun trigger(homeId: String, request: TriggerBaselineRequest): TriggerBaselineResponse {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(BaselineErrorCode.HOME_NOT_FOUND)

        val sessionId = UUID.randomUUID()
        val triggeredAt = OffsetDateTime.now(ZoneOffset.UTC)

        // PG INSERT는 EPIC 6.2 baseline.result Consumer에서 (필수 통계 필드는 GPU 계산 결과 후에 채워짐)
        val published = controlSystemPublisher.publish(
            homeId = home.homeId,
            command = ControlSystemPublisher.Command.START_SCAN,
            mode = ControlSystemPublisher.Mode.BASELINE_LEARNING,
        )
        if (!published) {
            log.warn(
                "control/system BASELINE_LEARNING publish failed: homeId={}, sessionId={}, reason={}",
                home.homeId, sessionId, request.reason,
            )
        }

        return TriggerBaselineResponse(
            homeId = home.homeId,
            sessionId = sessionId,
            triggeredAt = triggeredAt,
        )
    }

    @Transactional(readOnly = true)
    fun getCurrent(homeId: String): BaselineMetaResponse {
        homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(BaselineErrorCode.HOME_NOT_FOUND)

        val baseline = baselineRepository
            .findFirstByHomeIdAndStatusOrderByCalibratedAtDesc(homeId, Baseline.Status.ACTIVE)
            ?: throw BusinessException(BaselineErrorCode.BASELINE_NOT_FOUND)

        return BaselineMetaResponse(
            homeId = baseline.homeId,
            baselineVersion = baseline.baselineVersion,
            calibratedAt = baseline.calibratedAt,
            nLinks = baseline.nLinks,
            nSubcarriers = baseline.nSubcarriers,
            nModes = baseline.nModes,
            varianceExplained = baseline.varianceExplained,
            status = baseline.status.name,
        )
    }

    @Transactional(readOnly = true)
    fun getHistory(homeId: String, pageNumber: Int, pageSize: Int): PageResponse<BaselineHistoryItem> {
        if (pageNumber < 0 || pageSize !in 1..MAX_PAGE_SIZE) {
            throw BusinessException(
                CommonErrorCode.INVALID_REQUEST,
                "page는 0 이상, size는 1~$MAX_PAGE_SIZE 사이여야 합니다.",
            )
        }
        homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(BaselineErrorCode.HOME_NOT_FOUND)

        val page = baselineRepository.findAllByHomeIdOrderByTriggeredAtDesc(
            homeId, PageRequest.of(pageNumber, pageSize)
        )
        return PageResponse.from(page) { b ->
            BaselineHistoryItem(
                baselineVersion = b.baselineVersion,
                calibratedAt = b.calibratedAt,
                varianceExplained = b.varianceExplained,
                status = b.status.name,
                triggerReason = b.triggerReason.name,
            )
        }
    }

    companion object {
        private const val MAX_PAGE_SIZE = 100
    }
}
