"""5-13 (S14P31A206-490) postprocess 모듈.

도면 OCR 결과를 후처리하여 SPA polygon 및 region에 semantic label을 부여한다.

서브모듈:
  ocr_text_classify : OCR 토큰을 ROOM_LABEL/DIMENSION/AREA/META/OTHER 로 분류
  label_from_ocr    : (5-13b) region별 OCR + alias 매칭으로 semantic label 결정

class_name/class_id는 SPA 모델 원본을 보존하고, semantic 라벨은 별도 필드로 부여한다.
"""
from __future__ import annotations
