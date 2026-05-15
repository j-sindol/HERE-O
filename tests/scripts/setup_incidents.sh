#!/bin/bash
# MQTT 부하 테스트 전 ACTIVE incident 생성
# 테스트 빌딩(62, 70, 86, 102, 118)의 첫 번째 홈에 rescue 시작
#
# 사용법: bash setup_incidents.sh [stage=1~5]
# 예시:
#   bash setup_incidents.sh 3   # 빌딩 3개에 incident 생성

BASE_URL="https://k14a206.p.ssafy.io/api/v1"
STAGE=${1:-1}

# 빌딩별 originHomeId (각 빌딩의 첫 번째 홈)
declare -A BUILDINGS
BUILDINGS[62]="B62F1H1"
BUILDINGS[70]="B70F1H1"
BUILDINGS[86]="B86F1H1"
BUILDINGS[102]="B102F1H1"
BUILDINGS[118]="B118F1H1"

BUILDING_IDS=(62 70 86 102 118)

echo "=== Stage ${STAGE}: ${STAGE}개 빌딩에 ACTIVE incident 생성 ==="

for i in $(seq 0 $((STAGE-1))); do
    BLD_ID=${BUILDING_IDS[$i]}
    HOME_ID=${BUILDINGS[$BLD_ID]}

    echo "빌딩 ${BLD_ID} (${HOME_ID})에 rescue 시작..."
    RESPONSE=$(curl -s -X POST \
        "${BASE_URL}/homes/${HOME_ID}/rescue/start" \
        -H "Content-Type: application/json" \
        -d '{"reason": "LOAD_TEST"}')

    INCIDENT_ID=$(echo $RESPONSE | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('incidentId','ERROR'))" 2>/dev/null)
    echo "  → incident_id: ${INCIDENT_ID}"
done

echo ""
echo "=== 현재 ACTIVE incidents ==="
curl -s "${BASE_URL}/incidents?status=ACTIVE" | \
    python3 -c "
import sys, json
d = json.load(sys.stdin)
print(f'총 {d[\"totalElements\"]}건')
for i in d['items']:
    print(f'  incident {i[\"incidentId\"]}: building {i[\"buildingId\"]} ({i[\"mode\"]})')
" 2>/dev/null
