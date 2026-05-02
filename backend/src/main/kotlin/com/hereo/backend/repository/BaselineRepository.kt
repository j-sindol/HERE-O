package com.hereo.backend.repository

import com.hereo.backend.entity.Baseline
import org.springframework.data.domain.Page
import org.springframework.data.domain.Pageable
import org.springframework.data.jpa.repository.JpaRepository

interface BaselineRepository : JpaRepository<Baseline, Long> {
    fun findFirstByHomeIdAndStatusOrderByCalibratedAtDesc(
        homeId: String,
        status: Baseline.Status,
    ): Baseline?

    fun findFirstByHomeIdOrderByBaselineVersionDesc(homeId: String): Baseline?

    fun findAllByHomeIdAndStatus(homeId: String, status: Baseline.Status): List<Baseline>

    fun findAllByHomeIdOrderByTriggeredAtDesc(homeId: String, pageable: Pageable): Page<Baseline>

    fun existsBySessionId(sessionId: java.util.UUID): Boolean
}
