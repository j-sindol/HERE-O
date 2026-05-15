#!/bin/bash
# EC2에서 부하 테스트 중 메트릭을 수집하는 스크립트
# 사용법: bash collect_metrics.sh [출력파일명]
#
# 테스트 PC에서 실행:
#   ssh -i K14A206T.pem ubuntu@k14a206.p.ssafy.io "bash -s" < collect_metrics.sh > results/before/server_metrics.log

OUTPUT="${1:-/tmp/metrics_$(date +%Y%m%d_%H%M%S).log}"
INTERVAL=5   # 수집 주기 (초)
DURATION=600 # 수집 시간 (초, 기본 10분)

echo "=== HERE:O 서버 메트릭 수집 시작 ==="
echo "출력: $OUTPUT, 주기: ${INTERVAL}s, 시간: ${DURATION}s"
echo ""

END_TIME=$((SECONDS + DURATION))

while [ $SECONDS -lt $END_TIME ]; do
    TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
    echo "--- $TIMESTAMP ---"

    # 컨테이너 CPU/메모리
    echo "[docker stats]"
    docker stats --no-stream --format \
        "{{.Name}}\tCPU:{{.CPUPerc}}\tMEM:{{.MemUsage}}\tMEM%:{{.MemPerc}}"

    # PostgreSQL 활성 연결 수
    echo "[pg connections]"
    docker exec postgres psql -U "${POSTGRES_USER:-hereo}" \
        -c "SELECT count(*) as active_connections FROM pg_stat_activity WHERE state='active';" \
        2>/dev/null || echo "pg query failed"

    # HikariCP pool 상태 (actuator metrics)
    echo "[hikari pool]"
    curl -s "http://localhost:8080/actuator/metrics/hikaricp.connections.active" \
        2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); print('active:', d['measurements'][0]['value'])" \
        || echo "actuator not available"

    curl -s "http://localhost:8080/actuator/metrics/hikaricp.connections.pending" \
        2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); print('pending:', d['measurements'][0]['value'])" \
        || echo ""

    # Nginx 활성 연결 수
    echo "[nginx connections]"
    docker exec nginx nginx -s status 2>/dev/null || \
        ss -tn state established '( dport = :443 )' 2>/dev/null | wc -l | xargs echo "443 connections:"

    echo ""
    sleep $INTERVAL
done >> "$OUTPUT" 2>&1

echo "=== 수집 완료: $OUTPUT ==="
