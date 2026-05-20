package com.hereo.backend.building.dto

import java.math.BigDecimal
import java.time.OffsetDateTime

data class BuildingDetailResponse(
    val buildingId: Long,
    val name: String,
    val address: String,
    val floorCount: Int,
    val activeIncident: ActiveIncidentInfo?,
    val floors: List<FloorDetail>,
    val floorPlans: Map<String, FloorPlanInfo>,
    val homePlans: Map<String, FloorPlanInfo>,
) {
    data class FloorDetail(
        val floorNumber: Int,
        val floorPlanRef: String?,
        val homes: List<HomeDetail>,
    )

    data class HomeDetail(
        val homeId: String,
        val homeNumber: String,
        val homePlanRef: String?,
        val floorPlanZoneId: String?,
        val rpi: RpiInfo?,
        val fireSensor: FireSensorInfo?,
        val espNodes: List<EspNodeInfo>,
        val liveState: Any?,
    )

    data class RpiInfo(
        val rpiDeviceId: String,
    )

    data class FireSensorInfo(
        val serialNumber: String,
    )

    data class EspNodeInfo(
        val espNum: Int,
        val x: BigDecimal,
        val y: BigDecimal,
    )

    data class FloorPlanInfo(
        val floorPlanId: Long,
        val category: String,
        val typeCode: String,
        val ocrStatus: String,
        val polygonJson: Any?,
        val s3ImageUrl: String?,
        // Sprint 7: FLOOR pixel overlay. FE 가 둘 다 채워졌으면 이미지 모드, 아니면 polygon fallback.
        val displayOverlayUrl: String?,
        val zoneIndexUrl: String?,
        val zoneIndexMap: Map<String, String>?,
    )

    data class ActiveIncidentInfo(
        val incidentId: Long,
        val mode: String,
        val ignitionHomeId: String,
        val startedAt: OffsetDateTime,
    )
}
