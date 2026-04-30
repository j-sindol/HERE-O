package com.hereo.backend.entity

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.Id
import jakarta.persistence.Table
import jakarta.persistence.UniqueConstraint
import org.hibernate.annotations.CreationTimestamp
import org.hibernate.annotations.UpdateTimestamp
import java.math.BigDecimal
import java.time.OffsetDateTime

@Entity
@Table(
    name = "esp_node",
    uniqueConstraints = [
        UniqueConstraint(
            name = "uq_esp_node_home_num",
            columnNames = ["home_id", "esp_num"],
        ),
    ],
)
class EspNode(
    @Id
    @Column(name = "node_id", length = 50)
    var nodeId: String,

    @Column(name = "home_id", nullable = false, length = 50)
    var homeId: String,

    @Column(name = "esp_num", nullable = false)
    var espNum: Int,

    @Column(name = "x", nullable = false, precision = 10, scale = 4)
    var x: BigDecimal,

    @Column(name = "y", nullable = false, precision = 10, scale = 4)
    var y: BigDecimal,
) {
    @CreationTimestamp
    @Column(name = "registered_at", nullable = false, updatable = false)
    var registeredAt: OffsetDateTime? = null

    @UpdateTimestamp
    @Column(name = "updated_at", nullable = false)
    var updatedAt: OffsetDateTime? = null

    @Column(name = "last_seen_at")
    var lastSeenAt: OffsetDateTime? = null
}
