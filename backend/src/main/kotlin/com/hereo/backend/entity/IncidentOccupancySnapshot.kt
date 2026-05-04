package com.hereo.backend.entity

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.EnumType
import jakarta.persistence.Enumerated
import jakarta.persistence.GeneratedValue
import jakarta.persistence.GenerationType
import jakarta.persistence.Id
import jakarta.persistence.Table
import java.time.OffsetDateTime

// TODO(EPIC 3): person_positions(JSONB), alive_node_esp_nums(INTEGER[]) 매핑 추가
//   - JSONB: Hibernate 6의 @JdbcTypeCode(SqlTypes.JSON) 또는 hypersistence-utils
//   - INTEGER[]: PG array 매핑은 추가 작업 필요
@Entity
@Table(name = "incident_occupancy_snapshot")
class IncidentOccupancySnapshot(
    @Column(name = "incident_id", nullable = false)
    var incidentId: Long,

    @Column(name = "home_id", nullable = false, length = 50)
    var homeId: String,

    @Column(name = "snapshot_at", nullable = false)
    var snapshotAt: OffsetDateTime,

    @Column(name = "person_count", nullable = false)
    var personCount: Int,

    @Enumerated(EnumType.STRING)
    @Column(name = "vital_status", nullable = false, length = 20)
    var vitalStatus: VitalStatus,
) {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "snapshot_id")
    var snapshotId: Long? = null

    enum class VitalStatus { STABLE, WEAK, NONE, UNKNOWN }
}
