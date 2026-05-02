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

    // DB write 없음 — INSERT는 EPIC 6.2 baseline.result Consumer에서 처리.
    // TODO(EPIC 6.2): 동시 호출 방어를 위해 PENDING 레코드 패턴(또는 별도 baseline_session 테이블) 도입 검토.
    //   현재는 trigger 두 번 빠르게 호출 시 두 session이 publish됨. consumer 측 중복 처리 정책 확정 후 결정.
    @Transactional(readOnly = true)
    fun trigger(homeId: String, request: TriggerBaselineRequest): TriggerBaselineResponse {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(BaselineErrorCode.HOME_NOT_FOUND)

        val sessionId = UUID.randomUUID()
        val triggeredAt = OffsetDateTime.now(ZoneOffset.UTC)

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

    // TODO(EPIC 6.2): consumer가 새 baseline INSERT 시 기존 ACTIVE → SUPERSEDED 전환 책임을 가짐.
    //   비즈니스 규칙상 homeId 당 ACTIVE 1개만 존재해야 함. 필요 시 DB partial unique index 추가 검토.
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
