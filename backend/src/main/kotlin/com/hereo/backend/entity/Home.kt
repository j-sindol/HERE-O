package com.hereo.backend.entity

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.Id
import jakarta.persistence.Table
import jakarta.persistence.UniqueConstraint
import org.hibernate.annotations.CreationTimestamp
import java.time.OffsetDateTime

@Entity
@Table(
    name = "home",
    uniqueConstraints = [
        UniqueConstraint(
            name = "uq_home_building_floor_seq",
            columnNames = ["building_id", "floor_number", "home_seq"],
        ),
    ],
)
class Home(
    @Id
    @Column(name = "home_id", length = 50)
    var homeId: String,

    @Column(name = "building_id", nullable = false)
    var buildingId: Long,

    @Column(name = "floor_number", nullable = false)
    var floorNumber: Int,

    @Column(name = "home_seq", nullable = false)
    var homeSeq: Int,

    @Column(name = "home_number", nullable = false, length = 20)
    var homeNumber: String,

    @Column(name = "home_plan_id")
    var homePlanId: Long? = null,

    @Column(name = "floor_plan_zone_id", length = 50)
    var floorPlanZoneId: String? = null,
) {
    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    var createdAt: OffsetDateTime? = null

    @Column(name = "deleted_at")
    var deletedAt: OffsetDateTime? = null
}
