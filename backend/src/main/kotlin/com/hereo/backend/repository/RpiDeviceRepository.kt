package com.hereo.backend.repository

import com.hereo.backend.entity.RpiDevice
import org.springframework.data.jpa.repository.JpaRepository

interface RpiDeviceRepository : JpaRepository<RpiDevice, String> {
    fun findAllByHomeIdIn(homeIds: Collection<String>): List<RpiDevice>
    fun findByHomeId(homeId: String): RpiDevice?
}
