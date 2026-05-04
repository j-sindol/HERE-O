"""SSAFY 멀티캠퍼스 역삼 도면 PPT → PNG 자동 추출 스크립트.

5-9 (S14P31A206-432) — 자체 수집 도면 확보. SSAFY 시설팀 응답 PPT (17 층) 에서
각 슬라이드의 가장 큰 PICTURE = 본 도면으로 정의하고, overlay 아이콘 (덧씌운
가구·시설·HVAC 마킹 등) 은 별도 디렉토리에 분리 보존한다.

사용 예 (cwd = ai/, `ml.` 패키지 root 정합):

    cd ai && uv run python -m ml.datasets.floorplan_ssafy.extract_pptx \\
        --source /path/to/ppt.pptx \\
        --dest /path/outside/repo/floorplan_data/ssafy_yeoksam

의존성:

    cd ai && uv sync --extra floorplan-prep

DoD:
- 17 층 본 도면 PNG (extracted/{floor}.png) — B1F / B2F / B3-5F / 1F~20F
- overlay 아이콘 분리 (overlays/{floor}/overlay_NN.png) — 8F·11F·12F·14F·17F
- floorplan_manifest.yaml — 슬라이드별 메타 + 8F demo_target 마킹

Privacy / License:
- 추출 PNG, overlay, source.pptx 사본은 모두 **레포 외부** 저장 (decisions/04 M4-H 정합)
- 본 스크립트와 manifest YAML 만 repo commit 대상 (재현성 + evidence)
"""
from __future__ import annotations

import argparse
import shutil
from collections import Counter
from pathlib import Path

import yaml

DEFAULT_DEMO_TARGET = "8F"
DEMO_TARGET_OVERLAY_THRESHOLD = 3  # overlay 가 이 이상이면 별도 보존 (시연 타겟 외에도)


def _import_pptx():
    """python-pptx lazy import. floorplan-prep extra 미설치 시 명확한 에러."""
    try:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE
    except ImportError as exc:
        raise SystemExit(
            "python-pptx 미설치. 다음 명령으로 의존성 설치:\n"
            "  cd ai && uv sync --extra floorplan-prep"
        ) from exc
    return Presentation, MSO_SHAPE_TYPE


def iter_pictures(shapes, mso_shape_type=None):
    """PICTURE 도형을 group 재귀로 yield. mso_shape_type 미지정 시 lazy import."""
    if mso_shape_type is None:
        _, mso_shape_type = _import_pptx()
    for s in shapes:
        try:
            st = s.shape_type
        except Exception:
            continue
        if st == mso_shape_type.PICTURE:
            yield s
        elif st == mso_shape_type.GROUP:
            try:
                yield from iter_pictures(s.shapes, mso_shape_type)
            except Exception:
                continue


def get_floor_label(slide) -> str | None:
    """좌상단 직사각형 텍스트(B1F / 8F 등) 를 층 라벨로 사용."""
    for s in slide.shapes:
        try:
            if s.has_text_frame:
                t = s.text_frame.text.strip()
                if t and "F" in t.upper() and len(t) <= 10:
                    return t
        except Exception:
            continue
    return None


def safe_filename(label: str) -> str:
    return label.replace("~", "-").replace("/", "_").replace(" ", "")


def picture_area(p) -> int:
    try:
        return (p.width or 0) * (p.height or 0)
    except Exception:
        return 0


def extract(
    src: Path,
    dest_dir: Path,
    demo_target: str = DEFAULT_DEMO_TARGET,
) -> dict:
    """PPT 추출 본 함수. 호출자가 실제 디렉토리 / 시연 타겟 결정."""
    Presentation, mso_shape_type = _import_pptx()

    dest_dir.mkdir(parents=True, exist_ok=True)
    extract_dir = dest_dir / "extracted"
    overlay_dir = dest_dir / "overlays"
    extract_dir.mkdir(exist_ok=True)
    overlay_dir.mkdir(exist_ok=True)

    copy_path = dest_dir / "source.pptx"
    if not copy_path.exists():
        shutil.copy2(src, copy_path)

    prs = Presentation(str(copy_path))

    manifest: dict = {
        "source_file": src.name,
        "demo_target": demo_target,
        "extraction_policy": "largest PICTURE per slide = main floorplan",
        "slides": [],
    }

    for idx, slide in enumerate(prs.slides):
        slide_num = idx + 1
        label = get_floor_label(slide) or f"slide{slide_num}"
        safe = safe_filename(label)

        pictures = list(iter_pictures(slide.shapes, mso_shape_type))
        if not pictures:
            continue
        pictures.sort(key=picture_area, reverse=True)
        main_pic = pictures[0]
        overlays = pictures[1:]

        img = main_pic.image
        ext = img.ext
        main_path = extract_dir / f"{safe}.{ext}"
        main_path.write_bytes(img.blob)

        slide_entry = {
            "slide_index": slide_num,
            "floor_label": label,
            "main_floorplan": {
                "file": f"extracted/{main_path.name}",
                "size_bytes": len(img.blob),
                "width_in": round(main_pic.width / 914400, 2),
                "height_in": round(main_pic.height / 914400, 2),
                "format": ext,
            },
            "overlay_count": len(overlays),
            "has_overlays": bool(overlays),
        }

        is_demo = label.upper() == demo_target.upper()
        if is_demo or len(overlays) >= DEMO_TARGET_OVERLAY_THRESHOLD:
            sub_dir = overlay_dir / safe
            sub_dir.mkdir(exist_ok=True)
            entries = []
            for oi, op in enumerate(overlays):
                try:
                    oimg = op.image
                except Exception:
                    continue
                opath = sub_dir / f"overlay_{oi:02d}.{oimg.ext}"
                opath.write_bytes(oimg.blob)
                entries.append({
                    "file": f"overlays/{safe}/{opath.name}",
                    "left_in": round((op.left or 0) / 914400, 2),
                    "top_in": round((op.top or 0) / 914400, 2),
                    "width_in": round((op.width or 0) / 914400, 2),
                    "height_in": round((op.height or 0) / 914400, 2),
                    "name": op.name,
                })
            slide_entry["overlays"] = entries

        if is_demo:
            slide_entry["demo_target"] = True

        manifest["slides"].append(slide_entry)

    manifest_path = dest_dir / "floorplan_manifest.yaml"
    with open(manifest_path, "w", encoding="utf-8") as f:
        yaml.dump(manifest, f, allow_unicode=True, sort_keys=False)

    summary = {
        "manifest": str(manifest_path),
        "slides_processed": len(manifest["slides"]),
        "kinds": dict(Counter(s["floor_label"] for s in manifest["slides"])),
        "demo_target": demo_target,
    }
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--source", required=True, type=Path,
                    help="원본 PPT 경로 (예: '...멀티캠퍼스 역삼 도면_전달용.pptx')")
    ap.add_argument("--dest", required=True, type=Path,
                    help="출력 디렉토리 (반드시 레포 외부)")
    ap.add_argument("--demo-target", default=DEFAULT_DEMO_TARGET,
                    help=f"시연 타겟 층 라벨 (기본 {DEFAULT_DEMO_TARGET})")
    args = ap.parse_args()

    if not args.source.is_file():
        raise SystemExit(f"source 파일 없음: {args.source}")

    summary = extract(args.source, args.dest, demo_target=args.demo_target)
    print(f"[extract] manifest -> {summary['manifest']}")
    print(f"[extract] slides processed: {summary['slides_processed']}")
    print(f"[extract] demo_target: {summary['demo_target']}")


if __name__ == "__main__":
    main()
