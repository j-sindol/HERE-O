package com.hereo.backend.baseline.messaging

import java.math.BigDecimal
import java.time.OffsetDateTime
import java.util.UUID

/**
 * device-server-spec §1.6 control/baseline retained MQTT payload.
 * GPU 가 baseline.result.baseline 에 그대로 실어 보내고, 서버는 home_id/baseline_version 만 검증·교체 후
 * MQTT 로 그대로 전달한다.
 */
data class ControlBaselinePayload(
    val homeId: String,
    val baselineVersion: Int,
    val sessionId: UUID,
    val calibratedAt: OffsetDateTime,
    val nLinks: Int,
    val nSubcarriers: Int,
    val nModes: Int,
    val meanAmplitude: List<List<Double>>,
    val environmentalModes: List<List<Double>>,
    val modeEnergies: List<Double>,
    val varianceExplained: BigDecimal,
    val baselineEigenvalueCount: Int,
)
