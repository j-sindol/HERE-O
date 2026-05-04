# SSAFY 멀티캠퍼스 역삼 도면 (5-9, S14P31A206-432)

> SSAFY 시설팀 응답 도면 (멀티캠퍼스 역삼 17 층 PPT) 자동 추출 + **8F 시연 타겟 식별**.
> 본 모듈은 도면 PNG 자체는 보유하지 않는다 (Privacy / 저작권 정책 정합).

## 1. 목적

`decisions/04 M4-H` 자체 수집 도면 확보의 SSAFY 입력. R14 baseline 정합 — 시연 환경 = 1 mock 시연 환경 = **SSAFY 8F 강의장 (75석, 약 16.3m × 9.5m)**. 도면 + CSI 페어 데이터 source 1건이 본 task 의 핵심 기여.

## 2. Demo target = 8F

| 항목 | 값 |
|---|---|
| 후보 방 | 강의장 #1 (75석) 또는 강의장 #2 (75석) |
| 크기 | 약 16,276 ~ 16,708 mm × 9,490 ~ 10,500 mm |
| 토폴로지 | 직사각형, CARPET TILE, FL: ±0 |
| 시설 | LOCKER, 노트북 보관장, 블라인드, 엘리베이터 3 기, 화장실 |
| R14 정합 | 8 ESP32-S3 sub-mesh + 28 무방향 링크 + 9 block 분류 충분 |

## 3. 사용

의존성 설치 (cwd = ai/):

```bash
cd ai && uv sync --extra floorplan-prep
```

추출 실행 (cwd = ai/, `ml.` 패키지 root):

```bash
cd ai && uv run python -m ml.datasets.floorplan_ssafy.extract_pptx \
    --source "/path/to/멀티캠퍼스 역삼 도면_전달용.pptx" \
    --dest /path/outside/repo/floorplan_data/ssafy_yeoksam \
    --demo-target 8F
```

> **주의**: `ai/__init__.py` 가 없어 `ai.` prefix module path 는 동작하지 않는다.
> 반드시 `cd ai/` 후 `ml.` 패키지 root 로 실행한다 (기존 `ml.datasets.label_cli` 등 정합).

출력 구조 (모두 `--dest` 하위, 레포 외부):

```
<dest>/
├── source.pptx                       ← 원본 사본 (보존)
├── floorplan_manifest.yaml           ← 슬라이드별 메타 (본 디렉토리에도 복사)
├── extracted/
│   ├── B1F.png  B2F.png  B3-5F.png
│   ├── 1F.png   2F.png   3F.png    5F.png   6F.png   7F.png
│   ├── 8F.png  ←  *demo target*
│   ├── 10F.png  11F.png  12F.png  14F.png  17F.png
│   └── 18F.png  20F.png
└── overlays/                         ← 덧씌운 가구·시설 마킹 (5 개 층)
    ├── 8F/    overlay_00.png ~ overlay_09.png
    ├── 11F/   overlay_00.png ~ overlay_06.png
    ├── 12F/   overlay_00.png ~ overlay_11.png
    ├── 14F/   overlay_00.png ~ overlay_09.png
    └── 17F/   overlay_00.png ~ overlay_05.png
```

## 4. Privacy / License

- 원본 PPT (SSAFY 시설팀 제공) 및 추출 PNG / overlay 는 **레포 commit X**.
- 본 디렉토리 `.gitignore` 가 `*.png / *.pptx / extracted/ / overlays/` 차단.
- 외부 보관 위치는 본인 작업 환경에서만 유지하고 외부 공유 금지.
- `decisions/04 M4-H` PIPA opt-in / 익명화 / 1 년 보관 정책 정합.

## 5. Manifest schema (`floorplan_manifest.yaml`)

```yaml
source_file: <원본 PPT 파일명>
demo_target: 8F
extraction_policy: largest PICTURE per slide = main floorplan
slides:
  - slide_index: 1                       # 1-based
    floor_label: B1F
    main_floorplan:
      file: extracted/B1F.png            # dest 기준 상대 경로
      size_bytes: 150229
      width_in: 13.29
      height_in: 6.37
      format: png
    overlay_count: 0
    has_overlays: false
    # demo_target: true                  # 8F 만 추가
    # overlays: [...]                    # 8F·11F·12F·14F·17F 만 추가
```

## 6. 후속 task (5-9 scope 외)

| 후속 task | 진입 시점 |
|---|---|
| 5-5a M6 Layout Recommender PoC — 8F 강의장 polygon → 8 노드 추천 위치 skeleton | Sprint 2 |
| 8F 강의장 CSI 수집 — 시나리오 4 종 (통과 / 체류 / 다중 / 빈) | EMB 안정화 후 별도 task |
| 8F 강의장 사람 통과·체류 ground truth 라벨링 | CSI 수집 완료 후 별도 task |
| 5-5b M6 Layout 본 검증 (Phase 0-Layout MC + Phase 1 local MC) | Sprint 3 (5-5a + 5-6 + 5-9 의존) |
| (선택) 5-5b adversarial 다양성 보강용 추가 도면 — 거주 평형 1-2 건 | 5-5b 진입 시점 평가 후 결정 |

## 7. 참고

- `decisions/04 M4-H` 자체 수집 도면 확보 정책
- `decisions/14` R14 baseline (방 1 개 8 node sub-mesh + 28 링크 + 9 block)
- `decisions/02` M6 Layout Recommender 검증 게이트
