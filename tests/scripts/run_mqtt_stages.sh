#!/bin/bash
# MQTT 부하 테스트 — 빌딩 수 단계별 자동 실행
# Stage 1~5로 순서대로 실행하며 각 단계 결과를 저장
#
# 사전 조건:
#   pip install locust paho-mqtt
#   5개 빌딩 모두 ACTIVE incident 생성:
#     bash setup_incidents.sh 5
#
# 사용법:
#   bash run_mqtt_stages.sh
#   bash run_mqtt_stages.sh 3   # Stage 3까지만 실행

MAX_STAGE=${1:-5}
DURATION="5m"
BASE_URL="https://k14a206.p.ssafy.io"

mkdir -p ../results/before

echo "=========================================="
echo "  MQTT 부하 테스트 — 화재 시나리오"
echo "  Stage 1~${MAX_STAGE} 순차 실행"
echo "  각 Stage: ${DURATION}"
echo "=========================================="

for STAGE in $(seq 1 $MAX_STAGE); do
    HOMES=$((STAGE * 90))
    SPAWN_RATE=$((STAGE * 9))  # 10초 안에 모든 VU 기동

    echo ""
    echo "--- Stage ${STAGE}: 빌딩 ${STAGE}개, 홈 ${HOMES}개 ---"
    echo "  메시지 수: ${HOMES}홈 × 2회/초 = 초당 $((HOMES * 2))개"

    STAGE=${STAGE} locust \
        -f mqtt_burst.py \
        --headless \
        -u ${HOMES} \
        -r ${SPAWN_RATE} \
        --run-time ${DURATION} \
        --host ${BASE_URL} \
        --csv "../results/before/mqtt_stage${STAGE}" \
        2>&1 | tee "../results/before/mqtt_stage${STAGE}_log.txt"

    # 70초 대기: Mosquitto keepalive 60초 초과 → 잔존 연결 완전 정리
    # 15~30초면 Stage 4 연결이 남아 Stage 5 fd 한계 초과 실패 발생
    echo "Stage ${STAGE} 완료. 70초 대기 (Mosquitto 연결 정리)..."
    sleep 70
done

echo ""
echo "=== 전체 결과 요약 ==="
for STAGE in $(seq 1 $MAX_STAGE); do
    HOMES=$((STAGE * 90))
    CSV_FILE="../results/before/mqtt_stage${STAGE}_stats.csv"
    if [ -f "$CSV_FILE" ]; then
        echo "Stage ${STAGE} (빌딩${STAGE}개, 홈${HOMES}개):"
        python3 -c "
import csv
with open('${CSV_FILE}') as f:
    reader = csv.DictReader(f)
    for row in reader:
        if 'occupancy' in row.get('Name',''):
            print(f'  성공률: {100-float(row.get(\"Failure Count\",0))/max(float(row.get(\"Request Count\",1)),1)*100:.1f}%')
            print(f'  P50: {row.get(\"50%\",\"?\")}ms, P95: {row.get(\"95%\",\"?\")}ms')
" 2>/dev/null || echo "  결과 파일 파싱 실패"
    fi
done
