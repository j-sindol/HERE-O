package com.hereo.backend.entity

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.Id
import jakarta.persistence.IdClass
import jakarta.persistence.Table
import org.hibernate.annotations.CreationTimestamp
import java.io.Serializable
import java.time.OffsetDateTime

class FloorId(
    var buildingId: Long = 0,
    var floorNumber: Int = 0,
) : Serializable {
    override fun equals(other: Any?): Boolean {
        if (this === other) return true
        if (other !is FloorId) return false
        return buildingId == other.buildingId && floorNumber == other.floorNumber
    }

    override fun hashCode(): Int = 31 * buildingId.hashCode() + floorNumber
}

@Entity
@Table(name = "floor")
@IdClass(FloorId::class)
class Floor(
    @Id
    @Column(name = "building_id")
    var buildingId: Long,

    @Id
    @Column(name = "floor_number")
    var floorNumber: Int,

    @Column(name = "floor_plan_id")
    var floorPlanId: Long? = null,
) {
    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    var createdAt: OffsetDateTime? = null
}
