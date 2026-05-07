package com.hereo.backend.config

import jakarta.annotation.PostConstruct
import org.springframework.context.annotation.Configuration
import org.springframework.data.domain.Sort
import org.springframework.data.mongodb.core.MongoTemplate
import org.springframework.data.mongodb.core.index.Index
import java.util.concurrent.TimeUnit

/**
 * MongoDB 컬렉션 인덱스 부트스트랩.
 *
 * 부팅 시 ensureIndex로 인덱스를 보장한다. ensureIndex는 멱등(이미 있으면 skip)이라
 * 매 부팅마다 호출해도 안전.
 *
 * 명세: docs/db-schema.md §3 (MongoDB 컬렉션) 기반.
 */
@Configuration
class MongoIndexConfiguration(
    private val mongoTemplate: MongoTemplate,
) {

    @PostConstruct
    fun initIndexes() {
        migrateStaleIndexes()
        initFloorPlansIndexes()
        initBaselineValuesIndexes()
        initRawCsiChunksIndexes()
    }

    /** 구버전 잘못된 인덱스를 제거하여 ensureIndex 충돌 방지 */
    private fun migrateStaleIndexes() {
        // uq_session_id: sessionId(camelCase) → session_id(snake_case) 마이그레이션
        listOf("raw_csi_chunks", "baseline_values").forEach { col ->
            runCatching {
                mongoTemplate.indexOps(col).dropIndex("uq_session_id")
            }
            // 구버전이 없으면 무시, 신버전은 ensureIndex에서 생성
        }
        // uq_building_category_type: floor_plans에서 완전 제거
        runCatching {
            mongoTemplate.indexOps("floor_plans").dropIndex("uq_building_category_type")
        }
    }

    private fun initFloorPlansIndexes() {
        mongoTemplate.indexOps("floor_plans").apply {
            // floorPlanId 기준 unique (upsert 쿼리 키와 일치)
            ensureIndex(
                Index()
                    .on("floorPlanId", Sort.Direction.ASC)
                    .unique()
                    .named("uq_floor_plan_id"),
            )
            // uq_building_category_type 제거: category/typeCode가 문서에 없어 null 충돌
        }
    }

    private fun initBaselineValuesIndexes() {
        mongoTemplate.indexOps("baseline_values").apply {
            ensureIndex(
                Index()
                    .on("homeId", Sort.Direction.ASC)
                    .on("baselineVersion", Sort.Direction.DESC)
                    .named("idx_home_version"),
            )
            // snake_case: mongoObjectMapper(SNAKE_CASE)로 직렬화되므로 session_id
            ensureIndex(
                Index()
                    .on("session_id", Sort.Direction.ASC)
                    .unique()
                    .named("uq_session_id"),
            )
        }
    }

    private fun initRawCsiChunksIndexes() {
        mongoTemplate.indexOps("raw_csi_chunks").apply {
            // snake_case: Document()에 직접 session_id 키로 저장
            ensureIndex(
                Index()
                    .on("session_id", Sort.Direction.ASC)
                    .unique()
                    .named("uq_session_id"),
            )
            ensureIndex(
                Index()
                    .on("homeId", Sort.Direction.ASC)
                    .on("startedAt", Sort.Direction.DESC)
                    .named("idx_home_started"),
            )
            // TTL: baseline 계산 후 30일 경과 시 자동 삭제 (db-schema.md §3.3)
            ensureIndex(
                Index()
                    .on("endedAt", Sort.Direction.ASC)
                    .expire(30, TimeUnit.DAYS)
                    .named("ttl_ended_at_30d"),
            )
        }
    }
}
