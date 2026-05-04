package com.hereo.backend.stomp.dto

import com.fasterxml.jackson.annotation.JsonInclude

/**
 * STOMP `/topic/buildings/{buildingId}/floor-plans` 푸시 데이터.
 * device-server-spec §3.3.2 `floor_plan.updated` (토픽 미정 → 본 작업에서 building scope로 확정).
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
data class FloorPlanOcrUpdated(
    val floorPlanId: Long,
    val buildingId: Long,
    val ocrStatus: String,
    val mongoDocId: String? = null,
    val errorCode: String? = null,
    val errorMessage: String? = null,
)
