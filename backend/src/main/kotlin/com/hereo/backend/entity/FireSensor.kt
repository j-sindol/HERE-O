package com.hereo.backend.entity

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.Id
import jakarta.persistence.Table
import org.hibernate.annotations.CreationTimestamp
import java.time.OffsetDateTime

@Entity
@Table(name = "fire_sensor")
class FireSensor(
    @Id
    @Column(name = "serial_number", length = 100)
    var serialNumber: String,

    @Column(name = "home_id", nullable = false, unique = true, length = 50)
    var homeId: String,
) {
    @CreationTimestamp
    @Column(name = "registered_at", nullable = false, updatable = false)
    var registeredAt: OffsetDateTime? = null

    @Column(name = "last_seen_at")
    var lastSeenAt: OffsetDateTime? = null
}
