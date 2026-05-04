package com.hereo.backend.entity

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.EnumType
import jakarta.persistence.Enumerated
import jakarta.persistence.GeneratedValue
import jakarta.persistence.GenerationType
import jakarta.persistence.Id
import jakarta.persistence.Table
import org.hibernate.annotations.CreationTimestamp
import java.time.OffsetDateTime

@Entity
@Table(name = "incident")
class Incident(
    @Column(name = "building_id", nullable = false)
    var buildingId: Long,

    @Column(name = "origin_home_id", nullable = false, length = 50)
    var originHomeId: String,

    @Enumerated(EnumType.STRING)
    @Column(name = "mode", nullable = false, length = 20)
    var mode: Mode,

    @Enumerated(EnumType.STRING)
    @Column(name = "status", nullable = false, length = 20)
    var status: Status,
) {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "incident_id")
    var incidentId: Long? = null

    @CreationTimestamp
    @Column(name = "started_at", nullable = false, updatable = false)
    var startedAt: OffsetDateTime? = null

    @Column(name = "ended_at")
    var endedAt: OffsetDateTime? = null

    @Column(name = "ended_by", length = 100)
    var endedBy: String? = null

    @Column(name = "signal_loss", nullable = false)
    var signalLoss: Boolean = false

    enum class Mode { FIRE, RESCUE }
    enum class Status { ACTIVE, CLOSED }
}
