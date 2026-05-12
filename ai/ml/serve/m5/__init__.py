"""M5 floorplan correction pipeline (PoC v1).

5-stage flow per design (P3a):
  Stage 1: STR/SPA + PaddleOCR + label_from_ocr  → base
  Stage 2: InternVL2-26B-AWQ × 5-pass             → vlm_proposal
  Stage 3: gemini-2.5-pro × 1-pass                → gemini_review
  Stage 4: applier (decision tree)                → candidate
  Stage 5: validator (geometry + IoU gate)        → final
"""
