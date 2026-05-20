#!/usr/bin/env python3
"""Sync the Edge Gateway fastmode model from an MLflow run.

The gateway intentionally does not keep model binaries in Git. This script
downloads the selected MLflow run artifacts into models/releases/<package>/ and
then refreshes models/current/ so src/pipeline/fastmode_inference.py can load it.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


DEFAULT_TRACKING_URI = "https://k14a206.p.ssafy.io/mlflow"
DEFAULT_RUN_ID = "8a6c65c8dc5749fc83ea07accb908bf1"
DEFAULT_ARTIFACTS = ("fastmode_manifest.json", "fastmode_m1_m3_realtime.joblib")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    tracking_uri = args.tracking_uri.rstrip("/")
    auth_header = _basic_auth_header(args.username, args.password)
    model_dir = args.model_dir.resolve()
    release_root = args.release_root.resolve()
    release_root.mkdir(parents=True, exist_ok=True)

    run = _get_run(tracking_uri, args.run_id, auth_header)
    run_info = run.get("run", {}).get("info", {})
    run_data = run.get("run", {}).get("data", {})
    experiment_id = str(run_info.get("experiment_id") or args.experiment_id or "").strip()
    if not experiment_id:
        raise SystemExit("experiment_id missing; pass --experiment-id or use a run metadata endpoint")

    package = _release_name(run_info, run_data, fallback=args.run_id)
    release_dir = release_root / package
    tmp_dir = Path(tempfile.mkdtemp(prefix=f".{package}.", dir=str(release_root)))
    try:
        for artifact_name in args.artifacts:
            _download_artifact(
                tracking_uri,
                experiment_id=experiment_id,
                run_id=args.run_id,
                artifact_name=artifact_name,
                target=tmp_dir / artifact_name,
                auth_header=auth_header,
            )

        manifest_path = tmp_dir / "fastmode_manifest.json"
        manifest = _read_json(manifest_path)
        artifact_path = tmp_dir / str(manifest.get("artifact_path") or "")
        if not artifact_path.exists():
            raise SystemExit(f"manifest artifact_path missing after download: {artifact_path.name}")

        deployment = {
            "deployed_at": _utc_ts(),
            "tracking_uri": tracking_uri,
            "mlflow_run_id": args.run_id,
            "experiment_id": experiment_id,
            "model_package": manifest.get("model_package") or package,
            "artifacts": sorted(path.name for path in tmp_dir.iterdir() if path.is_file()),
            "validation_status": manifest.get("validation_status"),
        }
        (tmp_dir / "deployment_manifest.json").write_text(
            json.dumps(deployment, ensure_ascii=True, indent=2) + "\n",
            encoding="utf-8",
        )

        if release_dir.exists():
            shutil.rmtree(release_dir)
        tmp_dir.replace(release_dir)
        _activate_release(release_dir, model_dir, activation=args.activation)
        print(json.dumps({"ok": True, "release_dir": str(release_dir), "model_dir": str(model_dir), **deployment}, indent=2))
        return 0
    except Exception:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        raise


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tracking-uri", default=os.getenv("MLFLOW_TRACKING_URI", DEFAULT_TRACKING_URI))
    parser.add_argument("--run-id", default=os.getenv("FASTMODE_MLFLOW_RUN_ID", DEFAULT_RUN_ID))
    parser.add_argument("--experiment-id", default=os.getenv("FASTMODE_MLFLOW_EXPERIMENT_ID", ""))
    parser.add_argument("--username", default=os.getenv("MLFLOW_TRACKING_USERNAME", ""))
    parser.add_argument("--password", default=os.getenv("MLFLOW_TRACKING_PASSWORD", ""))
    parser.add_argument("--model-dir", type=Path, default=Path(os.getenv("MODEL_INFERENCE_DIR", root / "models" / "current")))
    parser.add_argument("--release-root", type=Path, default=root / "models" / "releases")
    parser.add_argument(
        "--artifacts",
        nargs="+",
        default=list(DEFAULT_ARTIFACTS),
        help="Artifact filenames at the MLflow run artifact root.",
    )
    parser.add_argument(
        "--activation",
        choices=("copy", "symlink", "none"),
        default=os.getenv("FASTMODE_MODEL_ACTIVATION", "copy"),
        help="How to refresh models/current after downloading a release.",
    )
    return parser.parse_args(argv)


def _get_run(tracking_uri: str, run_id: str, auth_header: str | None) -> dict[str, Any]:
    url = f"{tracking_uri}/ajax-api/2.0/mlflow/runs/get?{urlencode({'run_id': run_id})}"
    return _get_json(url, auth_header)


def _artifact_download_url(tracking_uri: str, *, experiment_id: str, run_id: str, artifact_name: str) -> str:
    artifact_path = "/".join(
        quote(part.strip("/"), safe="")
        for part in (experiment_id, run_id, "artifacts", artifact_name)
    )
    return f"{tracking_uri}/ajax-api/2.0/mlflow-artifacts/artifacts/{artifact_path}"


def _download_artifact(
    tracking_uri: str,
    *,
    experiment_id: str,
    run_id: str,
    artifact_name: str,
    target: Path,
    auth_header: str | None,
) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    url = _artifact_download_url(
        tracking_uri,
        experiment_id=experiment_id,
        run_id=run_id,
        artifact_name=artifact_name,
    )
    request = Request(url)
    if auth_header:
        request.add_header("Authorization", auth_header)
    try:
        with urlopen(request, timeout=60) as response, target.open("wb") as fp:
            shutil.copyfileobj(response, fp)
    except (HTTPError, URLError) as exc:
        raise SystemExit(f"artifact download failed: {artifact_name}: {exc}") from exc


def _get_json(url: str, auth_header: str | None) -> dict[str, Any]:
    request = Request(url)
    if auth_header:
        request.add_header("Authorization", auth_header)
    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, json.JSONDecodeError) as exc:
        raise SystemExit(f"MLflow request failed: {url}: {exc}") from exc


def _activate_release(release_dir: Path, model_dir: Path, *, activation: str) -> None:
    if activation == "none":
        return
    if activation == "symlink":
        if model_dir.exists() or model_dir.is_symlink():
            if model_dir.is_dir() and not model_dir.is_symlink():
                shutil.rmtree(model_dir)
            else:
                model_dir.unlink()
        model_dir.parent.mkdir(parents=True, exist_ok=True)
        model_dir.symlink_to(release_dir, target_is_directory=True)
        return

    if model_dir.exists() or model_dir.is_symlink():
        if model_dir.is_dir() and not model_dir.is_symlink():
            shutil.rmtree(model_dir)
        else:
            model_dir.unlink()
    shutil.copytree(release_dir, model_dir)


def _release_name(run_info: dict[str, Any], run_data: dict[str, Any], *, fallback: str) -> str:
    tags = {str(item.get("key")): str(item.get("value")) for item in run_data.get("tags", [])}
    name = tags.get("model_package") or run_info.get("run_name") or fallback
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in str(name))


def _basic_auth_header(username: str, password: str) -> str | None:
    if not username and not password:
        return None
    token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _utc_ts() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


if __name__ == "__main__":
    raise SystemExit(main())
