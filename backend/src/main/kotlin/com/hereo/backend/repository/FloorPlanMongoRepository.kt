package com.hereo.backend.repository

import org.bson.types.ObjectId
import org.springframework.data.mongodb.core.MongoTemplate
import org.springframework.data.mongodb.core.query.Criteria
import org.springframework.data.mongodb.core.query.Query
import org.springframework.stereotype.Repository

@Repository
class FloorPlanMongoRepository(private val mongoTemplate: MongoTemplate) {

    fun findPolygonByDocId(docId: String): Any? {
        val doc = mongoTemplate.findById(docId, Map::class.java, COLLECTION) ?: return null
        return doc["polygonJson"]
    }

    /** docId → polygonJson (없는 docId 는 결과에 빠짐). */
    fun findPolygonsByDocIds(docIds: Collection<String>): Map<String, Any?> {
        if (docIds.isEmpty()) return emptyMap()
        val objectIds = docIds.mapNotNull { runCatching { ObjectId(it) }.getOrNull() }
        if (objectIds.isEmpty()) return emptyMap()
        val query = Query(Criteria.where("_id").`in`(objectIds))
        @Suppress("UNCHECKED_CAST")
        val docs = mongoTemplate.find(query, Map::class.java, COLLECTION) as List<Map<String, Any?>>
        return docs.mapNotNull { doc ->
            val id = (doc["_id"] as? ObjectId)?.toHexString() ?: return@mapNotNull null
            id to doc["polygonJson"]
        }.toMap()
    }

    companion object {
        private const val COLLECTION = "floor_plans"
    }
}
