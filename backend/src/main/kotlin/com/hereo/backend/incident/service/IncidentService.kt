package com.hereo.backend.incident.service

import com.hereo.backend.common.dto.PageResponse
import com.hereo.backend.common.exception.BusinessException
import com.hereo.backend.common.exception.CommonErrorCode
import com.hereo.backend.device.messaging.ControlSystemPublisher
import com.hereo.backend.device.messaging.LiveStateCache
import com.hereo.backend.entity.Incident
import com.hereo.backend.incident.dto.CloseIncidentResponse
import com.hereo.backend.incident.dto.IncidentDetailResponse
import com.hereo.backend.incident.dto.IncidentItem
import com.hereo.backend.incident.dto.IncidentSnapshotInfo
import com.hereo.backend.incident.dto.RescueStartRequest
import com.hereo.backend.incident.dto.RescueStartResponse
import com.hereo.backend.incident.exception.IncidentErrorCode
import com.hereo.backend.repository.BuildingRepository
import com.hereo.backend.repository.HomeRepository
import com.hereo.backend.repository.IncidentOccupancySnapshotRepository
import com.hereo.backend.repository.IncidentRepository
import org.slf4j.LoggerFactory
import org.springframework.data.domain.PageRequest
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.time.OffsetDateTime
import java.time.ZoneOffset

@Service
class IncidentService(
    private val incidentRepository: IncidentRepository,
    private val incidentSnapshotRepository: IncidentOccupancySnapshotRepository,
    private val buildingRepository: BuildingRepository,
    private val homeRepository: HomeRepository,
    private val controlSystemPublisher: ControlSystemPublisher,
    private val liveStateCache: LiveStateCache,
) {

    private val log = LoggerFactory.getLogger(IncidentService::class.java)

    @Transactional(readOnly = true)
    fun search(
        status: Incident.Status?,
        buildingId: Long?,
        mode: Incident.Mode?,
        from: OffsetDateTime?,
        to: OffsetDateTime?,
        pageNumber: Int,
        pageSize: Int,
    ): PageResponse<IncidentItem> {
        if (pageNumber < 0 || pageSize !in 1..MAX_PAGE_SIZE) {
            throw BusinessException(
                CommonErrorCode.INVALID_REQUEST,
                "page는 0 이상, size는 1~$MAX_PAGE_SIZE 사이여야 합니다.",
            )
        }
        val pageable = PageRequest.of(pageNumber, pageSize)
        val page = incidentRepository.search(status, buildingId, mode, from, to, pageable)

        val buildingIds = page.content.map { it.buildingId }.distinct()
        val buildings = if (buildingIds.isEmpty()) emptyMap()
                        else buildingRepository.findAllById(buildingIds)
                            .mapNotNull { b -> b.buildingId?.let { it to b } }
                            .toMap()
        val incidentIds = page.content.mapNotNull { it.incidentId }
        val latestSnapshotsByIncident = if (incidentIds.isEmpty()) emptyMap()
                                        else incidentSnapshotRepository
                                            .findLatestPerIncidentHome(incidentIds)
                                            .groupBy { it.incidentId }

        return PageResponse.from(page) { i ->
            val building = buildings[i.buildingId]
            val snaps = latestSnapshotsByIncident[i.incidentId] ?: emptyList()
            // ACTIVE 이벤트에 스냅샷이 없는 동안은 LiveStateCache로 보정
            val useLiveCache = i.status == Incident.Status.ACTIVE && snaps.isEmpty()
            val liveStates = if (useLiveCache) {
                // RESCUE 모드는 originHomeId 단독 스캔 — 다른 home의 캐시 데이터 오염 방지
                val homes = homeRepository
                    .findAllByBuildingIdAndDeletedAtIsNullOrderByFloorNumberAscHomeSeqAsc(i.buildingId)
                val scanHomeIds = if (i.mode == Incident.Mode.RESCUE) setOf(i.originHomeId)
                                  else homes.map { it.homeId }.toSet()
                homes.filter { it.homeId in scanHomeIds }
                    .mapNotNull { liveStateCache.get(it.homeId) }
            } else emptyList()
            IncidentItem(
                incidentId = i.incidentId!!,
                buildingId = i.buildingId,
                buildingName = building?.name ?: "",
                address = building?.address ?: "",
                mode = i.mode.name,
                status = i.status.name,
                startedAt = i.startedAt!!,
                endedAt = i.endedAt,
                lastUpdatedAt = snaps.maxOfOrNull { it.snapshotAt }
                    ?: liveStates.mapNotNull { it.lastSignalAt }.maxOrNull()
                    ?: i.endedAt
                    ?: i.startedAt!!,
                ignitionHomeId = i.originHomeId,
                activeHomeCount = if (useLiveCache) liveStates.count { it.personCount > 0 }
                                  else snaps.count { it.personCount > 0 },
                signalLoss = i.signalLoss,
            )
        }
    }

    @Transactional(readOnly = true)
    fun getDetail(incidentId: Long): IncidentDetailResponse {
        val incident = incidentRepository.findById(incidentId).orElseThrow {
            BusinessException(IncidentErrorCode.INCIDENT_NOT_FOUND)
        }
        val snapshots = incidentSnapshotRepository
            .findAllByIncidentIdOrderBySnapshotAtAsc(incidentId)
            .map {
                IncidentSnapshotInfo(
                    snapshotAt = it.snapshotAt,
                    homeId = it.homeId,
                    personCount = it.personCount,
                    status = it.vitalStatus.name,
                    personPositions = it.personPositions,
                    aliveNodeEspNums = it.aliveNodeEspNums.toList(),
                )
            }
        return IncidentDetailResponse(
            incidentId = incident.incidentId!!,
            buildingId = incident.buildingId,
            mode = incident.mode.name,
            status = incident.status.name,
            startedAt = incident.startedAt!!,
            // TODO(EPIC 5): snapshot 매핑 도입 후 max(snapshotAt) 사용
            lastUpdatedAt = snapshots.maxByOrNull { it.snapshotAt }?.snapshotAt
                ?: incident.endedAt
                ?: incident.startedAt!!,
            endedAt = incident.endedAt,
            endedBy = incident.endedBy,
            ignitionHomeId = incident.originHomeId,
            snapshots = snapshots,
        )
    }

    @Transactional
    fun close(incidentId: Long): CloseIncidentResponse {
        val incident = incidentRepository.findById(incidentId).orElseThrow {
            BusinessException(IncidentErrorCode.INCIDENT_NOT_FOUND)
        }
        if (incident.status == Incident.Status.CLOSED) {
            throw BusinessException(IncidentErrorCode.INCIDENT_ALREADY_CLOSED)
        }
        incident.status = Incident.Status.CLOSED
        incident.endedAt = OffsetDateTime.now(ZoneOffset.UTC)
        // TODO: 인증 도입 시 SecurityContext의 사용자 식별자로 교체
        incident.endedBy = "system"

        val targetHomeIds = when (incident.mode) {
            Incident.Mode.FIRE -> homeRepository
                .findAllByBuildingIdAndDeletedAtIsNullOrderByFloorNumberAscHomeSeqAsc(incident.buildingId)
                .map { it.homeId }
            Incident.Mode.RESCUE -> listOf(incident.originHomeId)
        }
        targetHomeIds.forEach { homeId ->
            val published = controlSystemPublisher.publish(
                homeId = homeId,
                command = ControlSystemPublisher.Command.STOP_SCAN,
                mode = ControlSystemPublisher.Mode.IDLE,
            )
            if (!published) {
                log.warn(
                    "control/system STOP_SCAN publish failed: incidentId={}, homeId={}",
                    incident.incidentId, homeId,
                )
            }
        }

        return CloseIncidentResponse(
            incidentId = incident.incidentId!!,
            status = incident.status.name,
            endedAt = incident.endedAt!!,
        )
    }

    @Transactional
    fun rescueStart(homeId: String, request: RescueStartRequest): RescueStartResponse {
        val home = homeRepository.findByHomeIdAndDeletedAtIsNull(homeId)
            ?: throw BusinessException(IncidentErrorCode.HOME_NOT_FOUND)

        incidentRepository.findFirstByBuildingIdAndStatusOrderByStartedAtDesc(
            home.buildingId, Incident.Status.ACTIVE
        )?.let {
            throw BusinessException(IncidentErrorCode.ACTIVE_INCIDENT_EXISTS)
        }

        val saved = incidentRepository.save(
            Incident(
                buildingId = home.buildingId,
                originHomeId = home.homeId,
                mode = Incident.Mode.RESCUE,
                status = Incident.Status.ACTIVE,
            )
        )

        val published = controlSystemPublisher.publish(
            homeId = home.homeId,
            command = ControlSystemPublisher.Command.START_SCAN,
            mode = ControlSystemPublisher.Mode.RESCUE,
        )
        if (!published) {
            log.warn(
                "control/system START_SCAN publish failed: incidentId={}, homeId={}",
                saved.incidentId, home.homeId,
            )
        }

        return RescueStartResponse(
            incidentId = saved.incidentId!!,
            homeId = home.homeId,
            mode = saved.mode.name,
            startedAt = saved.startedAt!!,
        )
    }

    companion object {
        private const val MAX_PAGE_SIZE = 100
    }
}
