# pdf2md-ocr

[Español](README.md) · [Install](#install) · [Choose a model](#choose-a-model) · [OCR benchmarks](#how-good-is-the-ocr)

Convert scanned or digital PDFs to Markdown on an **Apple Silicon Mac**. Process a page or a folder tree and get two versions in one pass, one with text and one with embedded images. Your documents stay on your Mac. Terminal messages are in Spanish.

## What this adds to Docling

[Docling](https://docling-project.github.io/docling/reference/cli/) converts the documents and supports a wide range of models and formats. **pdf2md-ocr** helps you keep a collection of Markdown files up to date.

If you already converted 500 PDFs and add five, repeat the same command. It processes just the five additions, preserves subfolders and writes both versions in one OCR pass. Preview the work with `--dry-run`. For other output formats or a broader model selection, use Docling directly.

<table>
<tr><th>Sample PDF</th><th>Unlimited-OCR 2 output</th></tr>
<tr>
<td width="38%"><a href="examples/sample.pdf"><img src="examples/sample.png" alt="Spanish worksheet with a bean plant and a table of measurements" width="260"></a></td>
<td valign="top">

**¿Cuánto creció el poroto?**

En el huerto del curso plantamos un poroto y medimos la altura del tallo cada tres días.

| Día | Altura del tallo | Observación |
|---|---|---|
| 1 | 1,5 cm | Asoma el primer brote. |
| 4 | 4,0 cm | Se abren las dos primeras hojas. |
| 7 | 8,5 cm | Se observan seis hojas. |

[View the PDF](examples/sample.pdf) · [Read the full Markdown](examples/sample.md)

</td></tr>
</table>

## Choose a model

Use a Mac with an **M1 or newer Apple chip**, [macOS 14 or later and Metal access](https://ml-explore.github.io/mlx/build/html/install.html). This includes Apple Silicon versions of the MacBook Air, MacBook Pro, iMac, Mac mini, Mac Studio and Mac Pro. Intel Macs are unsupported.

| Unified memory | Recommendation |
|---|---|
| **8 GB** | Start with `--model granite-docling` on one page. SmolDocling is another option. Avoid Unlimited-OCR 2, which exceeded 10 GB in our test. |
| **16 GB** | Recommended for Unlimited-OCR 2, especially for scans, names and tables. We tested all three models on a 16 GB M4. |
| **24 GB or more** | Extra room for long documents, many images or other open apps. |

We measured only the 16 GB M4. Separately, [okraPDF tested Granite Docling using Docling on an 8 GB M1](https://okrapdf.com/blog/parse-pdf-offline-docling-chandra-ollama/). Memory needs vary with the documents and other applications.

## Install

Use native **Python 3.12** for Apple Silicon from [Python.org](https://www.python.org/downloads/macos/) or run `brew install python@3.12`. Allow about 10 GB of disk space for the software and default model, plus your documents.

Open Terminal and clone the project. You can also [download the ZIP](https://github.com/k-dennett/pdf2md-ocr/archive/refs/heads/main.zip), extract it and enter the directory containing `pyproject.toml`.

```sh
git clone https://github.com/k-dennett/pdf2md-ocr.git
cd pdf2md-ocr
```

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install .
pdf2md-ocr --list-models
```

<details>
<summary>Install with uv instead of pip</summary>

If you have [uv](https://docs.astral.sh/uv/), it can install Python 3.12 for you. Use this block in place of the one above from the project directory.

```sh
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install .
pdf2md-ocr --list-models
```

</details>

In a new terminal, return to the project folder and run `source .venv/bin/activate`.

## First conversion

**For an 8 GB Mac or a smaller download**, try Granite Docling.

```sh
pdf2md-ocr --doctor --model granite-docling
pdf2md-ocr --input examples/sample.pdf --model granite-docling
```

**For 16 GB or more**, try Baidu's Unlimited-OCR 2, the default.

```sh
pdf2md-ocr --doctor
pdf2md-ocr --input examples/sample.pdf
```

`--doctor` checks your setup and tells you if the model is missing. The first job that needs OCR downloads the selected model from Hugging Face and loads it automatically. You don't need an API key or a server. Pass `--model` each time you want a different model from the default.

| Output file | Contents |
|---|---|
| `output_markdown/text/sample.md` | Text and tables with placeholders for detected images |
| `output_markdown/with-images/sample.md` | The same document with detected images embedded |

### Prepare for offline use

Use `pdf2md-ocr --download-model` to download the default model. To download only Granite Docling, specify its name. You can replace `granite-docling` with `unlimited-ocr-2` or `smoldocling` in both commands.

```sh
pdf2md-ocr --download-model granite-docling
HF_HUB_OFFLINE=1 pdf2md-ocr --input examples/sample.pdf --model granite-docling --output offline-test
```

## Convert a folder or a page range

```sh
# Preview the files and the method for each conversion.
pdf2md-ocr --input "my PDFs" --model granite-docling --output results --dry-run --verbose

# Convert the folder and its subfolders with the smaller model.
pdf2md-ocr --input "my PDFs" --output results --model granite-docling

# Save only text for pages 2 through 5.
pdf2md-ocr --input report.pdf --pages 2-5 --format text --model granite-docling
```

Without `--input`, the program looks in `input_pdfs/`. Use `--pages 3-3` for a single page. Each range gets its own filenames. Use `--format images` for the embedded-image version only.

**Selectable text.** Automatic mode reads text directly when all selected pages have a simple layout. If any page looks scanned or complex, the OCR model processes the whole selection. For headings or tables, try `--mode ocr`.

**Running again.** The program skips up-to-date outputs and writes only missing versions. Changing the PDF, conversion method or OCR model used can replace existing files. Keep manual edits separately and choose a different `--output` when comparing models. Use `--force` to regenerate the requested versions.

## How good is the OCR?

### Local test in Spanish

We converted three one-page PDFs on a **16 GB M4**. The batch included the science worksheet, a letter and a tilted, low-contrast receipt. Timing covers the complete batch, including model loading and both Markdown versions, with downloads excluded.

| Available model | Download | Peak memory | Batch time | Errors in 316 words and numbers |
|---|---:|---:|---:|---:|
| [Unlimited-OCR 2](https://huggingface.co/mlx-community/Unlimited-OCR-2-bf16) | 6.85 GB | 10.3 GB | 38.0 s | 11 |
| [Granite Docling 258M](https://huggingface.co/ibm-granite/granite-docling-258M-mlx) | 640 MB | 3.0 GB | 16.1 s | 12 |
| [SmolDocling 256M](https://huggingface.co/docling-project/SmolDocling-256M-preview-mlx-bf16) | 518 MB | 2.8 GB | 15.9 s | 14 |

**Granite Docling** took less than half the time of Unlimited-OCR 2 and made one more error. Only **Unlimited-OCR 2** spelled “Ñuñoa” correctly. All three recovered the three data rows and omitted the worksheet header and footer. Check names, figures and tables against the original.

The table shows medians across three rounds and the highest process memory footprint observed on macOS. We counted missing, extra and changed words or numbers, including accent errors. This is a small sample using fictional data. [Reproduce the test](CONTRIBUTING.md#comparar-los-modelos).

### Comparison with other AI models

In an [IBM evaluation of 20,502 pages and 12,671 tables](https://arxiv.org/html/2611.37727v1#S9), Unlimited-OCR 2 outperformed Granite Docling 258M on text and table detection. IBM's newer models scored higher on text similarity. Higher scores are better in both columns.

| Model | Similarity to reference text | Tables located | Available here |
|---|---:|---:|---|
| Granite Docling V2 2B | 95.8% | 70.6% | No |
| Granite Docling V2 500M | 94.0% | 67.7% | No |
| MinerU 2.5 Pro | 93.0% | 72.0% | No |
| **Unlimited-OCR 2** | **88.2%** | **69.2%** | Yes |
| Granite Docling 258M | 76.7% | 50.5% | Yes |

IBM compared the full text on each page, including table cells. Detecting a table does not guarantee that every cell is correct. The study uses different inputs and metrics from the local test. IBM did not include SmolDocling in these two tables.

## Troubleshooting

- **Command missing.** Activate the environment with `source .venv/bin/activate` or run `.venv/bin/pdf2md-ocr --help`.
- **Download fails.** Check your connection and disk space. Run `unset HF_HUB_OFFLINE` and retry `--download-model` with the selected name.
- **Metal or memory error.** Run `pdf2md-ocr --doctor` in Terminal. Check that Python runs natively on arm64. Close memory-intensive apps and try `--model granite-docling --pages 1-1`.
- **Interrupted batch.** Repeat the command to resume pending jobs. The interrupted document restarts from the beginning. Use `--verbose` to inspect errors.

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE). Dependencies and downloaded models retain their own licenses.
