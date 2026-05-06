package com.hereo.backend.repository

import org.bson.Document
import org.bson.types.ObjectId
import org.springframework.data.mongodb.core.MongoTemplate
import org.springframework.data.mongodb.core.query.Criteria
import org.springframework.data.mongodb.core.query.Query
import org.springframework.data.mongodb.core.query.Update
import org.springframework.stereotype.Repository

@Repository
class FloorPlanMongoRepository(private val mongoTemplate: MongoTemplate) {

    /**
     * polygon JSON 을 floor_plans 컬렉션에 upsert 하고 _id 를 반환.
     * 재업로드(re-OCR) 시 동일 floorPlanId 문서를 덮어씀.
     */
    fun insertPolygon(floorPlanId: Long, buildingId: Long, polygonJson: Any): String {
        val query = Query(Criteria.where("floorPlanId").`is`(floorPlanId))
        val update = Update()
            .set("floorPlanId", floorPlanId)
            .set("buildingId", buildingId)
            .set("polygonJson", polygonJson)
        val result = mongoTemplate.upsert(query, update, Document::class.java, COLLECTION)

        // upsert 로 생성된 경우 upsertedId, 기존 문서 업데이트 시 직접 조회
        val upsertedId = result.upsertedId
        return if (upsertedId != null) {
            upsertedId.asObjectId().value.toHexString()
        } else {
            mongoTemplate.findOne(query, Document::class.java, COLLECTION)
                ?.getObjectId("_id")?.toHexString()
                ?: throw IllegalStateException("upsert 후 _id 조회 실패: floorPlanId=$floorPlanId")
        }
    }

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
