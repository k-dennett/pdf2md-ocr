# pdf2md-ocr

[Español](README.md) · [Install](#install) · [Choose a model](#choose-a-model) · [Review the output](#review-the-output) · [OCR benchmarks](#how-good-is-the-ocr) · [Roadmap (Spanish)](ROADMAP.md)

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

### Upgrade from 0.1.0

From the updated project folder, activate your environment and reinstall the package. If you used uv, replace the second line with `uv pip install .`.

```sh
source .venv/bin/activate
python -m pip install --upgrade .
pdf2md-ocr --version
```

Check for `pdf2md-ocr 0.2.0`. Before updating a collection, add `--dry-run --verbose` to your usual command. Simple PDFs may now use direct extraction. A change in method can replace existing files.

If an older conversion is skipped with **Sin revisión previa**, choose a new output folder to generate a report and preserve your edits. Try this with the sample worksheet.

```sh
pdf2md-ocr --input examples/sample.pdf --output output_markdown/prueba-0.2.0 \
  --model granite-docling --quality-report --page-markers
```

Open `output_markdown/prueba-0.2.0/reports/with-images/sample.revision.md` and compare the warnings against the original worksheet.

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

To view the worksheet, run `open output_markdown/with-images/`. In Finder, right-click `sample.md` and choose **Open With → FluxMarkdown** or another viewer that supports embedded images. Compare the plant illustration and all three table rows with the [original PDF](examples/sample.pdf).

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

**Running again.** The program skips up-to-date outputs and writes only missing versions. Existing files may be replaced if you change the PDF, conversion method, either OCR model, `--page-markers` or `--include-margins`. Keep manual edits separately and choose a different `--output` when comparing versions. Use `--force` to regenerate the requested versions.

## Review the output

Each conversion checks pages automatically. Terminal warnings flag repetition, potentially truncated text, tables that could not be reconstructed, and entirely black or white images. On scanned pages, they also flag visible areas that recognition may have missed. Illustrations or dark backgrounds can trigger this warning.

**Images and forms.** In `with-images/`, the converter adds a small margin around each figure when a scan is available. If marks touch opposite edges of the crop, check that the entire figure is visible. Captions are preserved and automatic image labels such as “Bar chart” are omitted.

**Signatures.** If strokes continue beyond the top and bottom of an image, the converter tries to extend the crop to their endpoints. When a signature crosses a paragraph or list, part of that text may appear in the image. Check the PDF if the report still flags clipped edges.

**Tables.** If a table is empty, loses most of its rows or becomes plain text, the converter tries to include a crop from the PDF. It also looks for large grids that OCR missed. The report counts crops as images.

- In forms with blank numbered rows, OCR can repeat a label across every column of a merged cell. Markdown shows that label once. When the report says **Formulario editable con recorte de referencia**, compare the labels with the image next to the editable table. The labels may contain OCR errors.
- If one column repeats the same text in almost empty rows and the PDF grid has fewer rows, the version with images may show only the crop for that table. To keep the questionable transcription as well, use `--format both` and look in `text/`.
- Check names, numbers, signatures and nearby paragraphs. Borderless or skewed tables can be incomplete even when a crop is available.

**Markdown formatting.** OCR restores numbered captions when they match a single figure or table, removes duplicate bullets and groups nested lists when a pattern repeats. When a footnote reference and its note can be paired on the same page, both numbers appear in superscript. Look for **Cambios de formato** in the report to see which pages changed.

**Headings and navigation.** Open the outline in your viewer to navigate between sections. The converter marks lettered sections and numbered subsections as headings when they follow a clear sequence. If OCR skips an isolated line near a form, the converter can read that area again with the same model. It inserts a heading when it recognizes the section marker and can locate the following paragraph. Converting only a few pages may leave too little context to identify the sequence.

This example converts a PDF outside the project and saves just the version with images and its report. Replace `$HOME/Documents/Circular.pdf` with your file's path and keep the quotes.

```sh
pdf2md-ocr \
  --input "$HOME/Documents/Circular.pdf" \
  --output results \
  --format images \
  --quality-report \
  --page-markers
```

1. Open the folder with `open results/`. Check `reports/with-images/Circular.revision.md` for pages to review. The summary shows time spent on the first reading, the second reading if used, and review and saving. Use `--verbose` to see these times in the terminal. If you also generate the text version, its report goes in `reports/text/`.
2. Open `with-images/Circular.md` in a text editor. With `--page-markers`, you can search for a particular page, for example `<!-- Página 25 -->`. These comments preserve the PDF page numbers and stay hidden in rendered Markdown.
3. Compare the flagged pages with the PDF. Also check names, figures, footnotes and tables. **There may be omissions or mistakes even if no warnings appear.**

If a notice, figure title or reference is missing, try `--include-margins` with a different output folder. It includes items Docling recognized as page headers or footers. It can add page numbers or repeated titles.

Repeating the command shows saved warnings for up-to-date files the program skips, even with `--dry-run`. If the results of the checks are already on file, add `--quality-report` to the conversion command to generate a report without repeating OCR. The report describes the original conversion and does not assess later manual edits.

To apply these improvements to a PDF you already converted, choose a new folder with `--output` or use `--force` if you want to replace the existing files.

### Recover text with a second model

If OCR stops early, repeats a line or misses part of a page, add `--fallback-model` and choose a different model. Try this combination on a Mac with at least 16 GB of memory. Replace the path with your own PDF.

```sh
pdf2md-ocr \
  --input "$HOME/Documents/Circular.pdf" \
  --output second-pass \
  --model granite-docling --fallback-model unlimited-ocr-2 \
  --format images --quality-report --page-markers
```

Granite processes the document. Unlimited-OCR 2 reads only those pages that show signs of missing text. The second model may download the first time it is needed. Direct text extraction from simple PDFs still skips OCR.

Open the report in `second-pass/reports/with-images/`. The **Segunda lectura** section lists each page the program tried to recover and the outcome.

- If Granite or SmolDocling keeps repeating a single line at the same position, the converter can stop that reading early and send the page to the second model. This requires `--fallback-model`.
- When the second model recovers the full text of an omitted header or footer, the report records the recovery under **Segunda lectura** and clears the warning.
- The program can add missing paragraphs at the beginning or end of a page or recover text from an empty page or one stuck in a loop. It preserves images from the first pass. When the improvement is uncertain, it keeps the first reading.
- If the second model fails, the program saves the first reading of the affected pages. Repeating the command processes the pending PDF again.

## How good is the OCR?

### Local test in Spanish

We converted three one-page PDFs on a **16 GB M4**. The batch included the science worksheet, a letter and a tilted, low-contrast receipt. Timing covers the complete batch, including model loading and both Markdown versions, with downloads excluded.

| Available model | Download | Peak memory | Batch time | Differences in 316 words and numbers |
|---|---:|---:|---:|---:|
| [Unlimited-OCR 2](https://huggingface.co/mlx-community/Unlimited-OCR-2-bf16) | 6.85 GB | 10.3 GB | 38.0 s | 11 |
| [Granite Docling 258M](https://huggingface.co/ibm-granite/granite-docling-258M-mlx) | 640 MB | 3.0 GB | 16.1 s | 12 |
| [SmolDocling 256M](https://huggingface.co/docling-project/SmolDocling-256M-preview-mlx-bf16) | 518 MB | 2.8 GB | 15.9 s | 14 |

**Granite Docling** took less than half the time of Unlimited-OCR 2 and had one more difference. Only **Unlimited-OCR 2** spelled “Ñuñoa” correctly. All three recovered the three data rows. For each model, 11 differences came from the worksheet header and footer excluded by the default export. To evaluate the full page, repeat the benchmark with `--include-margins`.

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
