package com.hereo.backend.entity

import jakarta.persistence.Column
import jakarta.persistence.Entity
import jakarta.persistence.Id
import jakarta.persistence.IdClass
import jakarta.persistence.Table
import org.hibernate.annotations.CreationTimestamp
import org.hibernate.annotations.UpdateTimestamp
import java.io.Serializable
import java.math.BigDecimal
import java.time.OffsetDateTime

class EspNodeId(
    var homeId: String = "",
    var espNum: Int = 0,
) : Serializable {
    override fun equals(other: Any?): Boolean {
        if (this === other) return true
        if (other !is EspNodeId) return false
        return homeId == other.homeId && espNum == other.espNum
    }

    override fun hashCode(): Int = 31 * homeId.hashCode() + espNum
}

@Entity
@Table(name = "esp_node")
@IdClass(EspNodeId::class)
class EspNode(
    @Id
    @Column(name = "home_id", length = 50)
    var homeId: String,

    @Id
    @Column(name = "esp_num")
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
