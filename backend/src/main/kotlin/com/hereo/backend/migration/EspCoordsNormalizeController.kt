package com.hereo.backend.migration

import org.springframework.context.annotation.Profile
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RestController

/**
 * Sprint 6 ESP 좌표 정규화 일회성 운영 엔드포인트.
 *
 * 운영(prod) 프로파일에서는 빈이 등록되지 않아 엔드포인트가 노출되지 않는다.
 * dev/local 환경에서 dry-run 으로 결과를 확인한 뒤 실제 마이그레이션을 수행하는 패턴 권장.
 *
 * 사용 예시:
 *   POST /api/v1/admin/migrations/esp-coords-normalize?dryRun=true   → 시뮬레이션만
 *   POST /api/v1/admin/migrations/esp-coords-normalize?dryRun=false  → 실제 UPDATE
 *
 * 자세한 운영 가이드: docs/sprint6-esp-coords-migration-guide.md
 */
@RestController
@RequestMapping("/api/v1/admin/migrations")
@Profile("local", "dev")
class EspCoordsNormalizeController(
    private val service: EspCoordsNormalizeService,
) {

    @PostMapping("/esp-coords-normalize")
    fun normalize(
        @RequestParam(defaultValue = "true") dryRun: Boolean,
    ): EspCoordsNormalizeService.Report {
        return service.normalize(dryRun)
    }
}
