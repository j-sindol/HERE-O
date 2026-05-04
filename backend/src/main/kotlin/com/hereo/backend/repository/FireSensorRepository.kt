package com.hereo.backend.repository

import com.hereo.backend.entity.FireSensor
import org.springframework.data.jpa.repository.JpaRepository

interface FireSensorRepository : JpaRepository<FireSensor, String> {
    fun findByHomeId(homeId: String): FireSensor?

    fun findAllByHomeIdIn(homeIds: Collection<String>): List<FireSensor>
}
