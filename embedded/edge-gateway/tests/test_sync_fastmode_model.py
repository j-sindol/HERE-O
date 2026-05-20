from pathlib import Path
import importlib.util
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sync_fastmode_model.py"
SPEC = importlib.util.spec_from_file_location("sync_fastmode_model", SCRIPT)
sync_fastmode_model = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = sync_fastmode_model
SPEC.loader.exec_module(sync_fastmode_model)


class SyncFastmodeModelTests(unittest.TestCase):
    def test_artifact_download_url_uses_ajax_artifact_proxy(self) -> None:
        url = sync_fastmode_model._artifact_download_url(
            "https://example.test/mlflow",
            experiment_id="3",
            run_id="abc123",
            artifact_name="fastmode_manifest.json",
        )

        self.assertEqual(
            url,
            "https://example.test/mlflow/ajax-api/2.0/mlflow-artifacts/artifacts/3/abc123/artifacts/fastmode_manifest.json",
        )

    def test_release_name_prefers_model_package_tag(self) -> None:
        name = sync_fastmode_model._release_name(
            {"run_name": "run name with spaces"},
            {"tags": [{"key": "model_package", "value": "hereo_csi_fastmode_20260520_v2"}]},
            fallback="fallback",
        )

        self.assertEqual(name, "hereo_csi_fastmode_20260520_v2")


if __name__ == "__main__":
    unittest.main()
