-- V4 home당 ACTIVE baseline 1개 보장 (baseline.result race condition 회피)
-- Refs: MR #95 리뷰 피드백
--
-- 동일 home_id 에 대해 두 개의 baseline.result 가 거의 동시에 도착하면 (서로 다른 sessionId)
-- 두 트랜잭션이 모두 기존 ACTIVE 를 SUPERSEDED 로 바꾸고 새 ACTIVE 를 INSERT 할 수 있어
-- ACTIVE 가 2개 생기는 write skew 가능. partial unique index 로 DB 단계에서 차단.
-- 서비스 코드는 두 번째 INSERT 의 DataIntegrityViolationException 을 catch 하여 dedup 처리.

CREATE UNIQUE INDEX IF NOT EXISTS uq_baseline_active_per_home
    ON baseline (home_id)
    WHERE status = 'ACTIVE';
