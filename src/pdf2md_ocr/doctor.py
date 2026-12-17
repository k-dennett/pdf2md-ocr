"""Check the local OCR environment without downloading or loading model weights."""

import json
import platform
import sys
from importlib import metadata
from pathlib import Path


def _check_metal():
    import mlx.core as mx

    if not mx.metal.is_available():
        raise RuntimeError("No Metal device available")
    # Force evaluation. Importing MLX alone can succeed with an unusable GPU.
    mx.sum(mx.arange(32), stream=mx.gpu).item()
    info = mx.device_info()
    return f"{info['device_name']}, {info['memory_size'] / 2**30:.0f} GiB unified memory"


def _weights_present(snapshot: Path) -> bool:
    index = snapshot / "model.safetensors.index.json"
    if not index.is_file():
        return False
    manifest = json.loads(index.read_text(encoding="utf-8"))
    shards = set(manifest["weight_map"].values())
    files = [snapshot / name for name in shards]
    return (
        bool(files)
        and all(path.is_file() and path.stat().st_size > 0 for path in files)
        and sum(path.stat().st_size for path in files) >= manifest["metadata"]["total_size"]
    )


def _model_status():
    from docling.datamodel.stage_model_specs import VLM_CONVERT_UNLIMITED_OCR2_MLX
    from huggingface_hub.constants import HF_HUB_CACHE, HF_HUB_OFFLINE

    spec = VLM_CONVERT_UNLIMITED_OCR2_MLX.model_spec
    folder = "models--" + spec.default_repo_id.replace("/", "--")
    snapshot = Path(HF_HUB_CACHE) / folder / "snapshots" / spec.revision
    return _weights_present(snapshot), HF_HUB_OFFLINE


def run_doctor() -> int:
    failed = False

    def report(ok, message):
        nonlocal failed
        failed |= not ok
        print(f"[{'OK' if ok else 'FAIL'}] {message}")

    system = platform.system()
    machine = platform.machine()
    macos = platform.mac_ver()[0]
    compatible = (
        system == "Darwin" and machine == "arm64" and int(macos.split(".")[0] or 0) >= 14
    )
    host = f"macOS {macos}" if system == "Darwin" else system
    report(compatible, f"{host} ({machine}) — requires macOS 14+ on Apple Silicon")
    report(sys.version_info[:2] == (3, 12), f"Python {platform.python_version()} — requires 3.12")

    missing = []
    for package in ("docling", "docling-core", "mlx", "mlx-vlm", "rich"):
        try:
            report(True, f"{package} {metadata.version(package)}")
        except metadata.PackageNotFoundError:
            missing.append(package)
            report(False, f"{package} missing — reinstall the project in this environment")

    if compatible and "mlx" not in missing:
        try:
            report(True, f"Metal: {_check_metal()}")
        except Exception as error:
            report(False, f"Metal: {error}. Run in a local terminal with GPU access.")

    if "docling" not in missing:
        try:
            cached, offline = _model_status()
            if cached:
                report(True, "Unlimited-OCR 2 weights found in the Hugging Face cache")
            elif offline:
                report(False, "Model weights missing or incomplete. Unset HF_HUB_OFFLINE for first use.")
            else:
                print("[INFO] First conversion will download missing model files (up to 6.7 GB).")
        except Exception as error:
            report(False, f"Cannot inspect the model cache: {error}")

    return int(failed)
