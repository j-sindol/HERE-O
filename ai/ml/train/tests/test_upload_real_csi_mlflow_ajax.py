from __future__ import annotations

from ml.train.upload_real_csi_mlflow_ajax import _iter_model_reports


def test_iter_model_reports_ignores_mlruns_artifacts(tmp_path) -> None:
    top_report = tmp_path / "m1" / "lightgbm_balanced" / "report.json"
    top_report.parent.mkdir(parents=True)
    top_report.write_text("{}", encoding="utf-8")
    copied_report = tmp_path / "mlruns" / "0" / "artifacts" / "m1" / "lightgbm_balanced" / "report.json"
    copied_report.parent.mkdir(parents=True)
    copied_report.write_text("{}", encoding="utf-8")

    assert _iter_model_reports(tmp_path) == [top_report]
