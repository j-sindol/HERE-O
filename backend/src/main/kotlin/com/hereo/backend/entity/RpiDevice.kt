package com.hereo.backend.entity

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.Id
import jakarta.persistence.Table
import org.hibernate.annotations.CreationTimestamp
import java.time.OffsetDateTime

@Entity
@Table(name = "rpi_device")
class RpiDevice(
    @Id
    @Column(name = "rpi_device_id", length = 100)
    var rpiDeviceId: String,

    @Column(name = "home_id", nullable = false, unique = true, length = 50)
    var homeId: String,
) {
    @CreationTimestamp
    @Column(name = "registered_at", nullable = false, updatable = false)
    var registeredAt: OffsetDateTime? = null

    @Column(name = "last_seen_at")
    var lastSeenAt: OffsetDateTime? = null
}
