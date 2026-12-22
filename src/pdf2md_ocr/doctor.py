"""Check the local OCR environment without downloading or loading model weights."""

import platform
import sys
from importlib import metadata

from pdf2md_ocr.models import DEFAULT_MODEL, MODELS, model_status


def _check_metal() -> tuple[str, float]:
    import mlx.core as mx

    if not mx.metal.is_available():
        raise RuntimeError("Metal no detectó una GPU disponible")
    # Force evaluation. Importing MLX alone can succeed with an unusable GPU.
    mx.sum(mx.arange(32), stream=mx.gpu).item()
    info = mx.device_info()
    return info["device_name"], info["memory_size"] / 2**30


def run_doctor(model: str = DEFAULT_MODEL) -> int:
    failed = False

    def report(ok, message):
        nonlocal failed
        failed |= not ok
        print(f"[{'OK' if ok else 'ERROR'}] {message}")

    system = platform.system()
    machine = platform.machine()
    macos = platform.mac_ver()[0]
    compatible = (
        system == "Darwin" and machine == "arm64" and int(macos.split(".")[0] or 0) >= 14
    )
    host = f"macOS {macos}" if system == "Darwin" else system
    platform_info = f"{host} ({machine})"
    if not compatible:
        platform_info += ". Se necesita un Mac con Apple Silicon y macOS 14 o posterior."
    report(compatible, platform_info)
    python_ok = sys.version_info[:2] == (3, 12)
    requirement = "" if python_ok else ". Instala Python 3.12."
    report(python_ok, f"Python {platform.python_version()}{requirement}")

    missing = []
    packages = ("docling", "docling-core", "pypdfium2", "ocrmac", "mlx", "mlx-vlm", "rich", "huggingface-hub")
    for package in packages:
        try:
            report(True, f"{package} {metadata.version(package)}")
        except metadata.PackageNotFoundError:
            missing.append(package)
            report(False, f"Falta {package}. Reinstala el proyecto en este entorno.")

    if compatible and "mlx" not in missing:
        try:
            device, memory = _check_metal()
            report(True, f"{device} con Metal y {memory:.0f} GiB de memoria unificada")
            if memory <= 8 and model == DEFAULT_MODEL:
                print(
                    "[INFO] Este Mac podría quedarse sin memoria con Unlimited-OCR 2. "
                    "Prueba un modelo más liviano con --model granite-docling."
                )
        except Exception as error:
            report(
                False,
                "No se pudo usar Metal. Ejecuta el comando en Terminal con acceso a la GPU."
                f"\n  {error}",
            )

    if "huggingface-hub" not in missing:
        spec = MODELS[model]
        try:
            cached, offline = model_status(model)
            if cached:
                report(True, f"{spec.name} está listo para usarse sin conexión.")
            elif offline:
                report(
                    False,
                    f"Faltan archivos de {spec.name}. Conéctate a internet, "
                    "ejecuta unset HF_HUB_OFFLINE y vuelve a intentarlo.",
                )
            else:
                print(f"[INFO] La primera vez que uses OCR se descargará {spec.name} (unos {spec.size}).")
        except Exception as error:
            report(False, f"No se pudo comprobar la descarga de {spec.name}. {error}")

    return int(failed)
