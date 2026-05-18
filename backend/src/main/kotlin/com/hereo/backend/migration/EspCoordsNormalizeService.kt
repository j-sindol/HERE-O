package com.hereo.backend.migration

import com.hereo.backend.entity.FloorPlan
import com.hereo.backend.repository.EspNodeRepository
import com.hereo.backend.repository.FloorPlanMongoRepository
import com.hereo.backend.repository.FloorPlanRepository
import com.hereo.backend.repository.HomeRepository
import org.slf4j.LoggerFactory
import org.springframework.context.annotation.Profile
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Transactional
import java.math.BigDecimal
import java.math.RoundingMode

/**
 * Sprint 6 일회성 마이그레이션 - ESP 노드의 (x, y) 좌표를 0~1 정규화 값으로 변환.
 *
 * 기존: HOME 도면 polygon 절대 좌표 (예: x=4.5, y=1.4 등)
 * 변경: HOME 도면 컨테이너 기준 정규화 좌표 (0~1)
 *
 * 변환 공식: new_x = x / polygon.width, new_y = y / polygon.height
 *
 * Polygon JSON 은 MongoDB `floor_plans` 컬렉션에 존재. ESP node 의 home 이 매핑된
 * HOME plan (Home.homePlanId → FloorPlan.mongoDocId) 에서 width/height 를 가져온다.
 *
 * 운영 환경에서는 admin 권한이 정착되기 전이라 local/dev 프로파일에서만 실행 가능하도록 제한.
 */
@Service
@Profile("local", "dev")
class EspCoordsNormalizeService(
    private val espNodeRepository: EspNodeRepository,
    private val homeRepository: HomeRepository,
    private val floorPlanRepository: FloorPlanRepository,
    private val floorPlanMongoRepository: FloorPlanMongoRepository,
) {
    private val log = LoggerFactory.getLogger(EspCoordsNormalizeService::class.java)

    data class Report(
        val totalNodes: Int,
        val updated: Int,
        val alreadyNormalized: Int,
        val skippedNoHomePlan: Int,
        val skippedNoPolygon: Int,
        val errors: List<String>,
        val dryRun: Boolean,
    )

    /**
     * @param dryRun true면 실제 UPDATE 를 수행하지 않고 변환 결과만 로그/리포트로 반환.
     */
    @Transactional
    fun normalize(dryRun: Boolean): Report {
        log.info("ESP 좌표 정규화 시작 (dryRun={})", dryRun)

        val allNodes = espNodeRepository.findAll()
        if (allNodes.isEmpty()) {
            return Report(0, 0, 0, 0, 0, emptyList(), dryRun)
        }

        // 1) ESP → home 매핑
        val homeIds = allNodes.map { it.homeId }.distinct()
        val homes = homeRepository.findAllById(homeIds).associateBy { it.homeId }

        // 2) home → HOME plan
        val planIds = homes.values.mapNotNull { it.homePlanId }.distinct()
        val plans = floorPlanRepository.findAllById(planIds).associateBy { it.floorPlanId!! }

        // 3) HOME plan → MongoDB polygon
        val mongoDocIds = plans.values.mapNotNull { it.mongoDocId }.distinct()
        val polygons = floorPlanMongoRepository.findPolygonsByDocIds(mongoDocIds)

        var updated = 0
        var alreadyNormalized = 0
        var skippedNoHomePlan = 0
        var skippedNoPolygon = 0
        val errors = mutableListOf<String>()

        for (node in allNodes) {
            val home = homes[node.homeId]
            if (home?.homePlanId == null) {
                skippedNoHomePlan++
                log.warn("[skip:no-home-plan] homeId={} espNum={}", node.homeId, node.espNum)
                continue
            }
            val plan = plans[home.homePlanId!!]
            if (plan == null || plan.category != FloorPlan.Category.HOME || plan.mongoDocId == null) {
                skippedNoPolygon++
                log.warn(
                    "[skip:no-polygon] homeId={} espNum={} homePlanId={}",
                    node.homeId, node.espNum, home.homePlanId,
                )
                continue
            }
            val polygon = polygons[plan.mongoDocId!!]
            val (w, h) = extractDimensions(polygon)
            if (w == null || h == null || w <= 0.0 || h <= 0.0) {
                skippedNoPolygon++
                log.warn(
                    "[skip:bad-polygon] homeId={} espNum={} mongoDocId={}",
                    node.homeId, node.espNum, plan.mongoDocId,
                )
                continue
            }

            val oldX = node.x.toDouble()
            val oldY = node.y.toDouble()

            // 이미 0~1 범위라면 idempotent: 스킵
            if (oldX in 0.0..1.0 && oldY in 0.0..1.0) {
                alreadyNormalized++
                continue
            }

            val newX = (oldX / w).coerceIn(0.0, 1.0)
            val newY = (oldY / h).coerceIn(0.0, 1.0)
            log.info(
                "[update] homeId={} espNum={} ({}, {}) / ({}, {}) → ({}, {})",
                node.homeId, node.espNum, oldX, oldY, w, h, newX, newY,
            )

            if (!dryRun) {
                node.x = BigDecimal(newX).setScale(4, RoundingMode.HALF_UP)
                node.y = BigDecimal(newY).setScale(4, RoundingMode.HALF_UP)
                espNodeRepository.save(node)
            }
            updated++
        }

        val report = Report(
            totalNodes = allNodes.size,
            updated = updated,
            alreadyNormalized = alreadyNormalized,
            skippedNoHomePlan = skippedNoHomePlan,
            skippedNoPolygon = skippedNoPolygon,
            errors = errors,
            dryRun = dryRun,
        )
        log.info("ESP 좌표 정규화 완료: {}", report)
        return report
    }

    /**
     * Polygon JSON 에서 width / height 추출. GPU 측 다양한 변종을 수용.
     * - {width, height, zones}
     * - {original_shape: [H, W, ...], regions: [...]}
     */
    private fun extractDimensions(raw: Any?): Pair<Double?, Double?> {
        if (raw !is Map<*, *>) return null to null
        // 우선: 직접 width/height
        val directW = (raw["width"] as? Number)?.toDouble()
        val directH = (raw["height"] as? Number)?.toDouble()
        if (directW != null && directH != null) return directW to directH

        // 대안: original_shape = [H, W, C?]
        val shape = raw["original_shape"] as? List<*>
        if (shape != null && shape.size >= 2) {
            val h = (shape[0] as? Number)?.toDouble()
            val w = (shape[1] as? Number)?.toDouble()
            return w to h
        }
        return null to null
    }
}
