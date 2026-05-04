package com.hereo.backend.entity

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.GeneratedValue
import jakarta.persistence.GenerationType
import jakarta.persistence.Id
import jakarta.persistence.Table
import org.hibernate.annotations.CreationTimestamp
import java.time.OffsetDateTime

@Entity
@Table(name = "building")
class Building(
    @Column(name = "building_code", nullable = false, unique = true, length = 50)
    var buildingCode: String,

    @Column(name = "name", nullable = false, length = 200)
    var name: String,

    @Column(name = "address", nullable = false, length = 500)
    var address: String,

    @Column(name = "floor_count", nullable = false)
    var floorCount: Int,
) {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "building_id")
    var buildingId: Long? = null

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    var createdAt: OffsetDateTime? = null

    @Column(name = "deleted_at")
    var deletedAt: OffsetDateTime? = null
}
