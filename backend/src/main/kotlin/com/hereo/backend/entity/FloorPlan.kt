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
import org.hibernate.annotations.UpdateTimestamp
import java.time.OffsetDateTime

@Entity
@Table(
    name = "floor_plan",
    uniqueConstraints = [
        UniqueConstraint(
            name = "uq_floor_plan_building_category_type",
            columnNames = ["building_id", "category", "type_code"],
        ),
    ],
)
class FloorPlan(
    @Column(name = "building_id", nullable = false)
    var buildingId: Long,

    @Enumerated(EnumType.STRING)
    @Column(name = "category", nullable = false, length = 10)
    var category: Category,

    @Column(name = "type_code", nullable = false, length = 20)
    var typeCode: String,

    @Column(name = "s3_image_key", nullable = false, length = 500)
    var s3ImageKey: String,

    @Enumerated(EnumType.STRING)
    @Column(name = "ocr_status", nullable = false, length = 30)
    var ocrStatus: OcrStatus,

    @Column(name = "mongo_doc_id", length = 100)
    var mongoDocId: String? = null,
) {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    @Column(name = "floor_plan_id")
    var floorPlanId: Long? = null

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    var createdAt: OffsetDateTime? = null

    @UpdateTimestamp
    @Column(name = "updated_at", nullable = false)
    var updatedAt: OffsetDateTime? = null

    enum class Category { FLOOR, HOME }
    enum class OcrStatus { PENDING_UPLOAD, PROCESSING, DONE, FAILED }
}
