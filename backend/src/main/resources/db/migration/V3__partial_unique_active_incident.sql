-- V3 건물당 ACTIVE incident 1개 보장 (firealarm race condition 회피)
-- Refs: S14P31A206-381 리뷰 피드백
--
-- 동시에 도착한 firealarm 두 건이 모두 "ACTIVE incident 없음" 을 읽고 INSERT를 시도하면
-- 같은 building에 ACTIVE 가 2개 생기는 write skew 가능. partial unique index 로 DB 단계에서 차단.
-- 백엔드 코드는 INSERT 시 DataIntegrityViolationException 을 catch 하여 두 번째 시도를 조용히 무시.

CREATE UNIQUE INDEX IF NOT EXISTS uq_incident_active_per_building
    ON incident (building_id)
    WHERE status = 'ACTIVE';
