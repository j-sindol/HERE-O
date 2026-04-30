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
        initFloorPlansIndexes()
        initBaselineValuesIndexes()
        initRawCsiChunksIndexes()
    }

    private fun initFloorPlansIndexes() {
        mongoTemplate.indexOps("floor_plans").apply {
            ensureIndex(
                Index()
                    .on("floorPlanId", Sort.Direction.ASC)
                    .unique()
                    .named("uq_floor_plan_id"),
            )
            ensureIndex(
                Index()
                    .on("buildingId", Sort.Direction.ASC)
                    .on("category", Sort.Direction.ASC)
                    .on("typeCode", Sort.Direction.ASC)
                    .unique()
                    .named("uq_building_category_type"),
            )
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
            ensureIndex(
                Index()
                    .on("sessionId", Sort.Direction.ASC)
                    .unique()
                    .named("uq_session_id"),
            )
        }
    }

    private fun initRawCsiChunksIndexes() {
        mongoTemplate.indexOps("raw_csi_chunks").apply {
            ensureIndex(
                Index()
                    .on("sessionId", Sort.Direction.ASC)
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
