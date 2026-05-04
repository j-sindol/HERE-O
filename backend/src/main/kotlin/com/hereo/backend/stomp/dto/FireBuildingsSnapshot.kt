package com.hereo.backend.stomp.dto

import com.hereo.backend.incident.dto.IncidentItem

data class FireBuildingsSnapshot(
    val items: List<IncidentItem>,
)
