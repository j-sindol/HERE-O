package com.hereo.backend.baseline.dto

import com.hereo.backend.entity.Baseline
import jakarta.validation.constraints.NotNull

data class TriggerBaselineRequest(
    @field:NotNull
    val reason: Baseline.TriggerReason,
)
