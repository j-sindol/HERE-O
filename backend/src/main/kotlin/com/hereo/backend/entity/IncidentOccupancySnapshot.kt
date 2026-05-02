package com.hereo.backend.entity

import io.hypersistence.utils.hibernate.type.array.IntArrayType
import io.hypersistence.utils.hibernate.type.json.JsonBinaryType
import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.EnumType
import jakarta.persistence.Enumerated
import jakarta.persistence.GeneratedValue
import jakarta.persistence.GenerationType
import jakarta.persistence.Id
import jakarta.persistence.Table
import org.hibernate.annotations.Type
import java.time.OffsetDateTime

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

    @Type(JsonBinaryType::class)
    @Column(name = "person_positions", nullable = false, columnDefinition = "jsonb")
    var personPositions: List<PersonPosition>,

    @Type(IntArrayType::class)
    @Column(name = "alive_node_esp_nums", nullable = false, columnDefinition = "integer[]")
    var aliveNodeEspNums: IntArray,
) {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "snapshot_id")
    var snapshotId: Long? = null

    enum class VitalStatus { STABLE, WEAK, NONE, UNKNOWN }
}
