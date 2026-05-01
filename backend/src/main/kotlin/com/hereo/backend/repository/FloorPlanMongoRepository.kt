package com.hereo.backend.repository

import org.springframework.data.mongodb.core.MongoTemplate
import org.springframework.stereotype.Repository

@Repository
class FloorPlanMongoRepository(private val mongoTemplate: MongoTemplate) {

    fun findPolygonByDocId(docId: String): Any? {
        val doc = mongoTemplate.findById(docId, Map::class.java, COLLECTION) ?: return null
        return doc["polygonJson"]
    }

    companion object {
        private const val COLLECTION = "floor_plans"
    }
}
