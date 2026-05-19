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
     * Sprint 7: ocr.result SUCCESS 한 도면의 polygon + pixel overlay 자산을 한 문서로 upsert.
     * 재업로드(re-OCR) 시 동일 floorPlanId 문서를 덮어씀.
     *
     * @param displayOverlayS3Key AI 가 산출 안 했으면 null
     * @param zoneIndexS3Key 동일
     * @param zoneIndexMap 동일
     */
    fun insertOcrResult(
        floorPlanId: Long,
        buildingId: Long,
        polygonJson: Any,
        displayOverlayS3Key: String?,
        zoneIndexS3Key: String?,
        zoneIndexMap: Map<String, String>?,
    ): String {
        val query = Query(Criteria.where("floorPlanId").`is`(floorPlanId))
        val update = Update()
            .set("floorPlanId", floorPlanId)
            .set("buildingId", buildingId)
            .set("polygonJson", polygonJson)
            .set("displayOverlayS3Key", displayOverlayS3Key)
            .set("zoneIndexS3Key", zoneIndexS3Key)
            .set("zoneIndexMap", zoneIndexMap)
        val result = mongoTemplate.upsert(query, update, Document::class.java, COLLECTION)

        val upsertedId = result.upsertedId
        return if (upsertedId != null) {
            upsertedId.asObjectId().value.toHexString()
        } else {
            mongoTemplate.findOne(query, Document::class.java, COLLECTION)
                ?.getObjectId("_id")?.toHexString()
                ?: throw IllegalStateException("upsert 후 _id 조회 실패: floorPlanId=$floorPlanId")
        }
    }

    /** 하위 호환 — polygon 만 갱신할 때 사용 (existing call sites). */
    fun insertPolygon(floorPlanId: Long, buildingId: Long, polygonJson: Any): String =
        insertOcrResult(floorPlanId, buildingId, polygonJson, null, null, null)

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

    /**
     * Sprint 7: docId 별 OCR 자산 묶음 (polygonJson + pixel overlay 키 + zone_index_map).
     * 없는 docId 는 결과에서 빠지며, 일부 필드가 null 인 경우 OcrAssets 안에서도 null.
     */
    data class OcrAssets(
        val polygonJson: Any?,
        val displayOverlayS3Key: String?,
        val zoneIndexS3Key: String?,
        val zoneIndexMap: Map<String, String>?,
    )

    fun findAssetsByDocIds(docIds: Collection<String>): Map<String, OcrAssets> {
        if (docIds.isEmpty()) return emptyMap()
        val objectIds = docIds.mapNotNull { runCatching { ObjectId(it) }.getOrNull() }
        if (objectIds.isEmpty()) return emptyMap()
        val query = Query(Criteria.where("_id").`in`(objectIds))
        @Suppress("UNCHECKED_CAST")
        val docs = mongoTemplate.find(query, Map::class.java, COLLECTION) as List<Map<String, Any?>>
        return docs.mapNotNull { doc ->
            val id = (doc["_id"] as? ObjectId)?.toHexString() ?: return@mapNotNull null
            @Suppress("UNCHECKED_CAST")
            val map = doc["zoneIndexMap"] as? Map<String, String>
            id to OcrAssets(
                polygonJson = doc["polygonJson"],
                displayOverlayS3Key = doc["displayOverlayS3Key"] as? String,
                zoneIndexS3Key = doc["zoneIndexS3Key"] as? String,
                zoneIndexMap = map,
            )
        }.toMap()
    }

    fun findAssetsByDocId(docId: String): OcrAssets? {
        val map = findAssetsByDocIds(listOf(docId))
        return map[docId]
    }

    companion object {
        private const val COLLECTION = "floor_plans"
    }
}
