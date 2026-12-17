# pdf2md-ocr

[Español](README.es.md) · [Sample PDF](examples/sample.pdf) · [Markdown result](examples/sample.md) · [Changelog](CHANGELOG.md)

Convert scanned or digital PDFs to Markdown on an **Apple Silicon Mac**. Process a single page, a document or a folder tree. One OCR pass produces a text version and a second version with embedded images.

<table>
<tr><th>Original PDF</th><th>Markdown from the sample</th></tr>
<tr>
<td width="42%"><a href="examples/sample.pdf"><img src="examples/sample.png" alt="Spanish science worksheet showing a bean plant and a table of measurements" width="310"></a></td>
<td valign="top">

```markdown
# ¿Cuánto creció el poroto?

En el huerto del curso plantamos un poroto
y medimos la altura del tallo cada tres días.
```

The sample is a one-page science worksheet with fictional data. OCR recovered the table below and detected the illustration.

| Día | Altura del tallo | Observación |
|---|---|---|
| 1 | 1,5 cm | Asoma el primer brote. |
| 4 | 4,0 cm | Se abren las dos primeras hojas. |
| 7 | 8,5 cm | Se observan seis hojas. |

[Read the complete output](examples/sample.md)

</td></tr>
</table>

## Before you install

| Requirement | What to check |
|---|---|
| Mac | Apple Silicon, macOS 14 or later and access to Metal. [MLX requirements](https://ml-explore.github.io/mlx/build/html/install.html) |
| Python | Native arm64 Python **3.12.x**. This project currently requires that minor version. |
| Storage | Allow at least 10 GB for setup, plus your files. The model is about 6.7 GB and the tested environment used about 1.9 GB. |
| Memory | Tested on an Apple M4 with 16 GB unified memory. The minimum has not been measured. |
| Network | Needed for installation and the first model download. OCR runs locally on your Mac. |

The installer handles Docling, MLX-VLM and Rich. You do not need Docker, Tesseract, Poppler, an API key or a paid OCR service. Git is optional if you download the ZIP.

## Install

Open Terminal. [Download the ZIP](https://github.com/k-dennett/pdf2md-ocr/archive/refs/heads/main.zip), extract it and enter the directory containing `pyproject.toml`, or use Git.

```sh
git clone https://github.com/k-dennett/pdf2md-ocr.git
cd pdf2md-ocr
```

### With Python and pip

Install Python 3.12 from [Python.org](https://www.python.org/downloads/macos/) or use `brew install python@3.12` if you already use Homebrew. The first command below should print `3.12.x arm64`.

```sh
python3.12 -c 'import platform; print(platform.python_version(), platform.machine())'
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install .
pdf2md-ocr --doctor
```

### With uv

If [uv](https://docs.astral.sh/uv/) is available, you can use this sequence instead. It can provision Python 3.12 for you.

```sh
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install .
pdf2md-ocr --doctor
```

In a new terminal, run `source .venv/bin/activate` from the project directory. You can also use `.venv/bin/pdf2md-ocr` directly.

## First conversion

```sh
pdf2md-ocr --input examples/sample.pdf
```

The first conversion downloads [Unlimited-OCR 2 in MLX format](https://huggingface.co/mlx-community/Unlimited-OCR-2-bf16) to the Hugging Face cache. [Docling](https://docling-project.github.io/docling/usage/model_catalog/) uses the `unlimited_ocr2_mlx` preset and a fixed revision of the model derived from [Baidu's Unlimited-OCR 2](https://huggingface.co/baidu/Unlimited-OCR-2). The CLI processes the PDF locally. To require offline operation after download, prefix the command with `HF_HUB_OFFLINE=1`.

| File | What you get |
|---|---|
| `output_markdown/text/sample.md` | Text and tables with `<!-- image -->` placeholders |
| `output_markdown/with-images/sample.md` | Markdown with detected images embedded as data URLs |

Compare the result with the original before relying on names, numbers or complex tables. OCR may change the reading order or omit headers and footers.

## Batch conversion

```sh
# Create the default folder, then place your PDFs and subfolders in it.
mkdir -p input_pdfs
pdf2md-ocr --dry-run --verbose
pdf2md-ocr

# Choose a folder and save only text.
pdf2md-ocr --input "/path/to/my PDFs" --output "output_markdown/reports" --format text

# Extract pages 2 through 5 into report.pages-2-5.md.
pdf2md-ocr --input report.pdf --pages 2-5

# Rebuild the sample with embedded images.
pdf2md-ocr --input examples/sample.pdf --format images --force
```

| Option | Behavior |
|---|---|
| `--input PATH` | Single PDF or recursive folder. Defaults to `input_pdfs/`. Extensions are case-insensitive. |
| `--output DIR` | Defaults to `output_markdown/`. Preserves subfolders relative to the input directory. |
| `--format both` | Default. Use `text` or `images` to create just one version. |
| `--pages START-END` | Inclusive range starting at 1. Use `3-3` for a single page. Ranges get separate filenames. |
| `--dry-run` | Show pending conversions and paths without loading the model or writing files. |
| `--force` | Replace the requested outputs even if the PDF is unchanged. |
| `--verbose` | Show skipped inputs and full error details. |
| `--doctor` | Check platform, packages, Metal and cached weights without downloading the model. |
| `--version`, `--help` | Print the installed version or command reference. |

**Running again.** Each output has a SHA-256 fingerprint of the PDF in `.pdf2md-ocr/` under the output directory. An unchanged PDF only needs missing formats. A changed PDF regenerates the requested formats and may overwrite manual edits. Older outputs without fingerprints use modification dates. Use separate output folders for unrelated files with identical names.

**Progress and errors.** The time estimate appears after at least five processed pages and 30 seconds of OCR. Redirected logs include a status update every 30 seconds. A bad PDF leaves the rest of the batch running. A model startup failure stops the batch. After Ctrl+C, rerun the command to restart the interrupted document or page range. Exit codes are `0` for success, `1` for processing or diagnostic failures, `2` for invalid arguments and `130` for interruption.

## Troubleshooting

- **Python is missing or shows `x86_64`.** Open a native terminal. With pyenv, use `pyenv versions` and choose an installed 3.12 version, e.g. `PYENV_VERSION=3.12.2 python3.12 -m venv .venv`. The uv steps above also work.
- **`No module named pip` in a uv environment.** Activate the environment and use `uv pip install .`.
- **Metal or MLX errors.** Run `pdf2md-ocr --doctor` in a terminal with GPU access. An isolated session can hide Metal even when MLX is installed.
- **Missing weights.** An informational message before the first run is expected. Check free space and internet access, then run `unset HF_HUB_OFFLINE` and retry.
- **Missing input.** Use `--input examples/sample.pdf` or create `input_pdfs/`. Relative paths start in the current working directory.

## Development and license

See [Contributing](CONTRIBUTING.md) for tests and development setup. The project is distributed under the [MIT License](LICENSE). Dependencies and downloaded model weights retain their own licenses.
