"""MLX models available to the CLI. Listing and planning work without Docling."""

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Model:
    name: str
    cli_name: str
    repo_id: str
    revision: str
    size: str


DEFAULT_MODEL = "unlimited_ocr2_mlx"
MODELS = {
    DEFAULT_MODEL: Model(
        "Unlimited-OCR 2",
        "unlimited-ocr-2",
        "mlx-community/Unlimited-OCR-2-bf16",
        "850d1e483f5a82a0597f0a45aac31b07ba840df2",
        "6,85 GB",
    ),
    "granite_docling": Model(
        "Granite Docling 258M",
        "granite-docling",
        "ibm-granite/granite-docling-258M-mlx",
        "e9939db25d2f296c8678d0491c4609a8c596c50a",
        "640 MB",
    ),
    "smoldocling": Model(
        "SmolDocling",
        "smoldocling",
        "docling-project/SmolDocling-256M-preview-mlx-bf16",
        "4439622f5b6897153243712a640ddde4e33fb8a8",
        "518 MB",
    ),
}


def parse_model(value: str) -> str:
    for key, spec in MODELS.items():
        if value.lower() in (key, spec.cli_name):
            return key
    raise argparse.ArgumentTypeError(
        f"Modelo desconocido {value!r}. Consulta las opciones con pdf2md-ocr --list-models."
    )


def model_cache_key(model: str) -> str:
    return f"{model}@{MODELS[model].revision}"


def list_models() -> None:
    print(f"{'--model':<18} {'Descarga':<10} Nombre")
    for key, spec in MODELS.items():
        name = spec.name + (" (predeterminado)" if key == DEFAULT_MODEL else "")
        print(f"{spec.cli_name:<18} {spec.size:<10} {name}")


def vlm_options(model: str, *, stop_loops=False):
    """Use the same MLX snapshot for conversion, download and offline checks."""
    from docling.datamodel.pipeline_options import VlmConvertOptions
    from docling.datamodel.vlm_engine_options import MlxVlmEngineOptions, VlmEngineType

    spec = MODELS[model]
    options = VlmConvertOptions.from_preset(model, engine_options=MlxVlmEngineOptions())
    # Docling shares the preset's model spec across callers. Only pin our copy.
    options = options.model_copy(deep=True)
    engine = options.model_spec.engine_overrides[VlmEngineType.MLX]
    if engine.repo_id != spec.repo_id:
        raise RuntimeError(
            f"Docling usa un repositorio distinto para {spec.name}. Reinstala pdf2md-ocr."
        )
    engine.revision = spec.revision
    if stop_loops and model in {"granite_docling", "smoldocling"}:
        from pdf2md_ocr.stopping import RepeatedTextStopper

        options.model_spec.extra_generation_config.setdefault("custom_stopping_criteria", []).append(
            RepeatedTextStopper
        )
    return options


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


def _snapshot_ready(snapshot: Path, model: str) -> bool:
    # A partial snapshot can have all weights but no tokenizer or chat template.
    required = ["config.json", "processor_config.json", "tokenizer.json", "tokenizer_config.json"]
    required.append("chat_template.json" if model == "smoldocling" else "chat_template.jinja")
    if model != DEFAULT_MODEL:
        required.append("preprocessor_config.json")
    files = [snapshot / name for name in required]
    return (
        all(path.is_file() and path.stat().st_size > 0 for path in files)
        and _weights_present(snapshot)
    )


def model_status(model: str) -> tuple[bool, bool]:
    """Return snapshot availability and offline mode without a network request."""
    from huggingface_hub.constants import HF_HUB_CACHE, HF_HUB_OFFLINE

    spec = MODELS[model]
    folder = "models--" + spec.repo_id.replace("/", "--")
    snapshot = Path(HF_HUB_CACHE) / folder / "snapshots" / spec.revision
    return _snapshot_ready(snapshot, model), HF_HUB_OFFLINE


def download_model(model: str) -> int:
    spec = MODELS[model]
    try:
        cached, offline = model_status(model)
        if not cached:
            if offline:
                raise RuntimeError("Conéctate a internet, ejecuta unset HF_HUB_OFFLINE y reintenta.")
            from huggingface_hub import snapshot_download

            print(f"Descargando {spec.name} (unos {spec.size})", flush=True)
            snapshot = snapshot_download(repo_id=spec.repo_id, revision=spec.revision)
            if not _snapshot_ready(Path(snapshot), model):
                raise RuntimeError("La descarga quedó incompleta. Revisa el espacio libre y reintenta.")
    except Exception as error:
        print(f"No se pudo descargar {spec.name}. {error}", file=sys.stderr)
        return 1

    print(f"{spec.name} está listo para usarse sin conexión.")
    return 0
