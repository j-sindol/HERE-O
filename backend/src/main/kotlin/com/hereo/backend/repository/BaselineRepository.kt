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

    fun findAllByHomeIdOrderByTriggeredAtDesc(homeId: String, pageable: Pageable): Page<Baseline>
}
