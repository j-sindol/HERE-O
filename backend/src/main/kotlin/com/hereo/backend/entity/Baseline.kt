package com.hereo.backend.entity

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.EnumType
import jakarta.persistence.Enumerated
import jakarta.persistence.GeneratedValue
import jakarta.persistence.GenerationType
import jakarta.persistence.Id
import jakarta.persistence.Table
import jakarta.persistence.UniqueConstraint
import org.hibernate.annotations.CreationTimestamp
import java.math.BigDecimal
import java.time.OffsetDateTime
import java.util.UUID

@Entity
@Table(
    name = "baseline",
    uniqueConstraints = [
        UniqueConstraint(
            name = "uq_baseline_home_version",
            columnNames = ["home_id", "baseline_version"],
        ),
    ],
)
class Baseline(
    @Column(name = "home_id", nullable = false, length = 50)
    var homeId: String,

    @Column(name = "baseline_version", nullable = false)
    var baselineVersion: Int,

    @Column(name = "session_id", nullable = false)
    var sessionId: UUID,

    @Enumerated(EnumType.STRING)
    @Column(name = "trigger_reason", nullable = false, length = 30)
    var triggerReason: TriggerReason,

    @Enumerated(EnumType.STRING)
    @Column(name = "status", nullable = false, length = 20)
    var status: Status,

    @Column(name = "n_links", nullable = false)
    var nLinks: Int,

    @Column(name = "n_subcarriers", nullable = false)
    var nSubcarriers: Int,

    @Column(name = "n_modes", nullable = false)
    var nModes: Int,

    @Column(name = "variance_explained", precision = 6, scale = 4)
    var varianceExplained: BigDecimal? = null,

    @Column(name = "baseline_eigenvalue_count")
    var baselineEigenvalueCount: Int? = null,

    @Column(name = "mongo_doc_id", length = 100)
    var mongoDocId: String? = null,

    @Column(name = "calibrated_at")
    var calibratedAt: OffsetDateTime? = null,
) {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "baseline_id")
    var baselineId: Long? = null

    @CreationTimestamp
    @Column(name = "triggered_at", nullable = false, updatable = false)
    var triggeredAt: OffsetDateTime? = null

    enum class TriggerReason { INSTALL, MANUAL_RECALIBRATION }
    enum class Status { ACTIVE, SUPERSEDED, FAILED }
}
