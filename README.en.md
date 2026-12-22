# pdf2md-ocr

[Español](README.md) · [Install](#install) · [First conversion](#first-conversion) · [Select pages](#convert-a-folder-or-select-pages) · [Resume](#resume-a-conversion) · [Review the output](#review-the-output) · [Critical data](#check-critical-data) · [Visual review](#visual-review-and-corrections) · [Trace sources](#trace-quotes-tables-and-figures) · [MCP assistants](#use-an-assistant) · [OCR benchmarks](#how-good-is-the-ocr) · [Roadmap (Spanish)](ROADMAP.md)

**Convert PDFs to Markdown and verify the evidence before quoting a figure.** Check Spanish names, amounts, dates, deadlines and table cells against the original page. Save a corrected copy, reuse decisions and trace a quote to its source. Terminal messages and reports are in Spanish.

Conversion runs locally on an **Apple Silicon Mac**. You can also review existing Markdown on **Linux**, including whole pages from [maehr/pdf2md](https://github.com/maehr/pdf2md). See the [comparison](COMPARACION.md), [Spanish evaluation](EVALUACION.md) and [compatibility guide](COMPATIBILIDAD.md).

**[Stable 1.0.0](https://github.com/k-dennett/pdf2md-ocr/releases/tag/v1.0.0) · In maintenance.** The 1.0.x series receives bug fixes, security patches and compatibility updates. [Report a bug](https://github.com/k-dennett/pdf2md-ocr/issues/new?template=bug.yml) · [Security](SECURITY.md) · [Pending independent review](VALIDACION.md)

## Try the review with known errors

After installation, run this from the project folder. The sample uses fictional data and requires no model downloads.

```sh
pdf2md-ocr --input benchmarks/es/desarrollo/pdf/biblioteca.pdf \
  --audit benchmarks/es/errores/biblioteca.md \
  --reference benchmarks/es/desarrollo/reference/biblioteca.md \
  --check-paragraphs --visual-review --export-json --output review-example
```

Open **`review-example/reports/critical/index.html`**. The report lists 12 discrepancies on four pages. Check article 15 on the first page and the swapped quantities 25 and 75 on page four.

![The reviewer checks article 15 in the PDF, replaces 16 in the Markdown and saves the correction](examples/critical-review.gif)

[View a still image](examples/critical-review.png) · [Save and reuse corrections](#visual-review-and-corrections)

**Already have Markdown?** Compare this [actual output of maehr/pdf2md `fast`](benchmarks/es/resultados/final/maehr/faros.md) with [page 4 of the PDF](benchmarks/es/final/pdf/faros.pdf#page=4). No second transcript or OCR pass is needed for this table.

```sh
pdf2md-ocr --input benchmarks/es/final/pdf/faros.pdf \
  --audit benchmarks/es/resultados/final/maehr/faros.md --pages 4 \
  --visual-review --export-json --output check-faros --fail-on critical
```

Expect exit code **3** and six cell alerts in `check-faros/reports/critical/index.html`. The first row label, "Borde norte", was split across two cells. The original has 101 under "Tarde" and 83 under "Madrugada". Ambiguous labels or missing coordinates can prevent this check.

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

To convert PDFs, use a Mac with an **M1 or newer Apple chip**, [macOS 14 or later and Metal access](https://ml-explore.github.io/mlx/build/html/install.html). For review on Linux, install the package with Python 3.12 and run the example above.

| Unified memory | Recommendation |
|---|---|
| **8 GB** | Start with `--model granite-docling` on one page. SmolDocling is another option. Avoid Unlimited-OCR 2, which exceeded 10 GB in our test. |
| **16 GB** | Recommended for Unlimited-OCR 2, especially for scans, names and tables. We tested all three models on a 16 GB M4. |
| **24 GB or more** | Extra room for long documents, many images or other open apps. |

We measured only the 16 GB M4. Separately, [okraPDF tested Granite Docling using Docling on an 8 GB M1](https://okrapdf.com/blog/parse-pdf-offline-docling-chandra-ollama/). Memory needs vary with the documents and other applications.

## Install

**Install from this repository.** The [`pdf2md-ocr` package on PyPI](https://pypi.org/project/pdf2md-ocr/) belongs to a different project. The dot in `python -m pip install .` selects the copy you downloaded.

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

<a name="upgrade-to-040"></a>

<a name="upgrade-to-050"></a>
<a name="upgrade-to-060"></a>

<a name="upgrade-to-070"></a>

### Upgrade to 1.0.0

From the updated project folder, activate your environment and reinstall the package. If you used uv, replace the second line with `uv pip install .`.

```sh
source .venv/bin/activate
python -m pip install --upgrade .
pdf2md-ocr --version
```

Check for `pdf2md-ocr 1.0.0`. Export your review decisions before upgrading. Completed 0.7.0 files with the same options are reused. Choose a new `--output` directory to benefit from the new table reader. Use [`--audit` with `--visual-review`](#visual-review-and-corrections) to check an existing conversion. Add `--dry-run --verbose` to preview the remaining work.

## First conversion

Try automatic mode on the science worksheet. The first command previews the job without downloading models or writing files. The second generates Markdown and review reports.

```sh
pdf2md-ocr --input examples/sample.pdf --model granite-docling --quality-report --page-markers --dry-run
pdf2md-ocr --input examples/sample.pdf --model granite-docling --quality-report --page-markers
```

The preview for this worksheet says **Docling sin OCR** (Docling without OCR). The first time Docling analyzes page layout or uses Apple Vision, it automatically downloads about **530 MB** of layout models. The program downloads the visual model you choose with `--model` from Hugging Face only when needed. You don't need an API key or a server.

| Output file | Contents |
|---|---|
| `output_markdown/text/sample.md` | Text and tables with placeholders for detected images |
| `output_markdown/with-images/sample.md` | The same document with detected images embedded |
| `output_markdown/reports/with-images/sample.revision.md` | Reading method and warnings for the version with images. The other report goes in `reports/text/` |

To view the worksheet, run `open output_markdown/with-images/`. In Finder, right-click `sample.md` and choose **Open With → FluxMarkdown** or another viewer that supports embedded images. Compare the plant illustration and all three table rows with the [original PDF](examples/sample.pdf).

### How the program reads each page

In `--mode auto`, the default, pages in the same PDF can use different methods.

| Page type | First pass |
|---|---|
| Simple text | Extracts text directly from the PDF. |
| Usable text with tables, columns or another complex layout | Docling analyzes the layout without OCR. |
| Scan or damaged text | Apple Vision recognizes the full page in Spanish and English. |
| No visible content | Keeps the page number in the report and page markers and skips OCR. |
| Solid or repeating decorative background without text | Keeps the page number and reports “fondo decorativo”. Both versions omit the background. |

If a reading fails or shows signs of truncated or repeated text, the program can try another method and ultimately use the [selected visual model](#choose-a-model). This is why the preview may differ from the final report.

Use **`--mode ocr`** to run the visual model on every selected page. For example, on a Mac with 16 GB or more you can compare the output of Unlimited-OCR 2, the default model, with your first conversion. On an 8 GB Mac, add `--model granite-docling`.

```sh
pdf2md-ocr --input examples/sample.pdf --mode ocr --output ocr-test --quality-report
```

### Prepare for offline use

`--download-model` prepares only the visual model. For offline use in automatic mode, also complete the [first conversion](#first-conversion) while online to download the additional layout models. Before disconnecting, test with a separate output folder so the program reads the worksheet again.

```sh
pdf2md-ocr --download-model granite-docling
pdf2md-ocr --doctor --model granite-docling
HF_HUB_OFFLINE=1 pdf2md-ocr --input examples/sample.pdf --model granite-docling --output offline-test
```

Pass the same `--model` on every conversion. If you use `--fallback-model`, download that model with `--download-model` as well.

## Convert a folder or select pages

```sh
# Preview pending files and the number of pages planned for each method.
pdf2md-ocr --input "my PDFs" --model granite-docling --output results --dry-run --verbose

# Convert the folder and its subfolders.
pdf2md-ocr --input "my PDFs" --output results --model granite-docling

# Save only text for pages 1, 3 and 7 through 10.
pdf2md-ocr --input report.pdf --pages 1,3,7-10 --format text --page-markers
```

Without `--input`, the program looks in `input_pdfs/`. Use `--format images` for the embedded-image version only or `--format both` for both versions.

**Page selection.** Count from the first PDF page, including the cover. Use `--pages 3` for one page or `--pages 2-5` for an inclusive range. You can combine ranges and individual pages. Each page appears once, in PDF order. The last example combines six pages in `output_markdown/text/report.pages-1,3,7-10.md`.

**Running again.** The program skips up-to-date outputs and writes only missing versions. Existing files may be replaced if you change the PDF, conversion method, either OCR model, `--page-markers` or `--include-margins`. Keep manual edits separately and choose a different `--output` when comparing versions. Use `--force` to regenerate the requested versions.

## Resume a conversion

If you close Terminal or press **Ctrl+C**, repeat the same command. Keep the original PDF, output folder and options. The program reuses complete blocks and reads the interrupted block again. It saves the final Markdown when the entire selection is complete.

By default, the program saves progress every **8 selected pages**. For more frequent saves on a slow document, choose a smaller block size at the start.

```sh
pdf2md-ocr --input report.pdf --output results --block-size 2 --quality-report
```

If you stop this example during page 5, add `--dry-run` to the command to check that the first four pages will be reused. Remove `--dry-run` to resume.

**If you started with `--force`, remove it to resume.** Each use of this option discards saved progress and restarts the selection from the beginning.

## Review the output

Each conversion checks pages automatically. Terminal warnings flag repetition, potentially truncated text, tables that could not be reconstructed, and entirely black or white images. On scanned pages, they also flag visible areas that recognition may have missed. Illustrations or dark backgrounds can trigger this warning.

**Images and forms.** In `with-images/`, the converter adds a small margin around each figure when a scan is available. If marks touch opposite edges of the crop, check that the entire figure is visible. Captions are preserved and automatic image labels such as “Bar chart” are omitted.

**Signatures.** If strokes continue beyond the top and bottom of an image, the converter tries to extend the crop to their endpoints. When a signature crosses a paragraph or list, part of that text may appear in the image. Check the PDF if the report still flags clipped edges.

**Tables.** If a table is empty, loses most of its rows or becomes plain text, the converter tries to include a crop from the PDF. It also looks for large grids that OCR missed. The report counts crops as images.

- If several labels appear together followed by a column of amounts, automatic mode may try another method. Check which amount belongs to each row in the PDF, even after a second reading.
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

1. Open the folder with `open results/`. Check `reports/with-images/Circular.revision.md` for pages to review. In **Comparación por página**, the **Método** column shows how each page was read. A dash in **Modelo** means there was no visual model prediction.
2. Open `with-images/Circular.md` in a text editor. With `--page-markers`, you can search for a particular page, for example `<!-- Página 25 -->`. These comments preserve the PDF page numbers and stay hidden in rendered Markdown.
3. Compare the flagged pages with the PDF. Also check names, figures, footnotes and tables. **There may be omissions or mistakes even if no warnings appear.**

When you resume a conversion, the summary shows how many pages were reused. It also lists time spent on the first pass, the optional second pass, and reviewing and saving the output. Use `--verbose` to see these times in the terminal.

If a notice, figure title or reference is missing, try `--include-margins` with a different output folder. It includes items Docling recognized as page headers or footers. It can add page numbers or repeated titles.

Repeating the command shows saved warnings for up-to-date files the program skips, even with `--dry-run`. If the results of the checks are already on file, add `--quality-report` to the conversion command to generate a report without repeating OCR. The report describes the original conversion and does not assess later manual edits.

To apply these improvements to a PDF you already converted, choose a new folder with `--output` or use `--force` if you want to replace the existing files.

### Check critical data

To review an existing conversion with page markers, run the following command from the project folder. This also checks manual edits. You can use either the `text/` or the `with-images/` folder.

```sh
pdf2md-ocr --input input_pdfs --audit output_markdown/with-images --output review
```

Open **`review/reports/critical/RESUMEN.md`**. Choose a report to see values that changed or appeared in just one reading. Page numbers link to the original PDF. The audit leaves the inputs untouched. Local reports may contain names and other sensitive data.

The checks target Spanish article references, folio numbers, exempt resolution numbers, dates, deadlines, names with labels or titles, percentages and amounts. If Markdown says “20 días” and the reference says “30 días”, check the PDF before deciding which to use.

**Scans and tables.** To check a scanned page or verify that an amount belongs to the right row and column, supply a reviewed transcript or an independent conversion using another model. To try the example worksheet after the [first conversion](#first-conversion), use the sample Markdown as a reference.

```sh
pdf2md-ocr --input examples/sample.pdf --audit output_markdown/text/sample.md \
  --reference examples/sample.md --output review-sample
```

- For a collection, pass a folder to `--reference` with matching subfolders and filenames ending in `.md`. For multipage PDFs use `--page-markers` during conversion. In a manual transcript, begin each page with a separate line like `<!-- Página 3 -->`, replacing 3 with the physical PDF page number. Use `--pages 1,3,7-10` to review a selection.
- Pages without a supplied reading use readable PDF text where available. This helps identify export losses. The PDF text and the Markdown may share errors. Both formats from the same conversion also share the same reading.
- Check simple numeric tables using the positions of digital text on the original page. For more complex tables provide a second editable table. Check ambiguous cells and handwritten corrections manually. The report and JSON can link a possible continuation on the next page. Rows keep their original page numbers.

For Markdown generated by maehr/pdf2md, use `--preserve-pages --split none` during conversion. Add `--check-paragraphs` to the audit to flag possible omissions and moves of longer passages. Add `--fail-on critical` to return exit code **3** after writing the reports if critical issues remain unresolved. `important` also covers important warnings and `any` includes minor warnings. Review failures and missing pages return **1**. A successful run can still include pages without comparable evidence.

During a new conversion, when two methods disagree about an existing critical value, the program keeps the first reading and flags the category in the terminal and in `--quality-report`. This protection applies to pages already selected for a retry. Use `--audit` to check the whole document.

### Visual review and corrections

Add `--visual-review` to see the original alongside both readings. Include `--reference` if you have a second reading.

```sh
pdf2md-ocr --input input_pdfs --audit output_markdown/with-images \
  --visual-review --output review
```

Open **`review/reports/critical/index.html`** in your browser. It works offline. Keep the `pages/` folder beside the HTML file. Store the report privately as it contains document text and images.

1. In **Pendientes** (pending), select **Crítica** to start with disagreements and possible content loss. Each page is listed under its highest unresolved priority. In **Todas** (all), you can filter by any warning or include pages with no warnings.
2. Check the original crop. If the program could not identify a unique location, zoom in or click the PDF name. **Ver cobertura** shows what was checked.
3. Choose **Confirmar** to keep the Markdown or **Corregir** to change it. Find or select the exact passage, enter the replacement and click **Guardar corrección**. Use **Reabrir** to undo a decision.
4. **Descargar Markdown** saves a copy of the current document. If you used `--pages`, it includes only those pages. Save your work across all documents with **Decisiones → Exportar JSON** before closing.

Choose **Decisiones → Medir revisión** to time a session. The timer pauses when you hide the tab. Resume it manually and export the JSON before leaving to include `review_seconds`.

**Confidence** describes the evidence available for the values checked. Even a high-confidence page may contain errors. **Severity** tells you what to review first.

| Confidence | Evidence |
|---|---|
| Alta (high) | Values agree with a second reading and there are no warnings. |
| Media (medium) | Values agree with the PDF text layer or there are lower-priority warnings. |
| Baja (low) | The readings disagree or there are serious signs of lost content. |
| Sin contraste (unchecked) | A second reading is missing or no comparable values were found. |
| No aplica (not applicable) | The page is blank or decorative. |

The browser tries to remember decisions at the same report path. Choose **Decisiones → Importar JSON** to restore them in another browser. To regenerate copies after conversion, use the same input folders and reference, if any.

```sh
pdf2md-ocr --input input_pdfs --audit output_markdown/with-images \
  --apply-review decisiones.json --output review
```

Find the copies under **`review/reviewed/`**. The original PDF and Markdown stay intact. If the source page or the passage being compared changes, the report flags it for another review and skips the previous decision. Check outstanding warnings before using the copies.

### Trace quotes, tables and figures

Add `--export-json` to an audit of existing Markdown. Multipage documents require a conversion with `--page-markers`.

```sh
pdf2md-ocr --input input_pdfs --audit output_markdown/with-images \
  --export-json --output review
```

Open **`review/reports/critical/REVISIONES.md`** to see outstanding reviews by document and priority. Include `--apply-review decisiones.json` and the original reference, if any, to count saved decisions and export corrected text.

In the same folder, **`collection.json`** links paragraphs, tables, cells and figures to their source document and physical page. Locations include a bounding box when supported by the evidence. Ambiguous matches retain the page link. Keep this file private as it contains document text.

[Lookup examples and format guide in Spanish](EXPORT.md) · [JSON Schema](src/pdf2md_ocr/collection.schema.json)

### Use an assistant

The optional local MCP server lets an assistant find quotes with page references, look up table cells and list pending reviews. Install it in your active environment with `python -m pip install '.[mcp]'` or `uv pip install '.[mcp]'`. The regular CLI works independently.

Configure your assistant to start `pdf2md-ocr-mcp` over `stdio` with `--root` pointing to the authorized PDF folder, `--collection` pointing to your exported `collection.json` and `--read-only`. Omit `--read-only` to enable temporary conversions during the session. Your assistant receives the content it requests. Only connect it to documents you are allowed to share with it.

[Example configuration and sample queries in Spanish](MCP.md)

### Recover text with a second model

If the visual model cuts text short, repeats a line or misses part of a page, add `--fallback-model` and choose a different model. Try this combination on a Mac with at least 16 GB of memory. Replace the path with your own PDF.

```sh
pdf2md-ocr \
  --input "$HOME/Documents/Circular.pdf" \
  --output second-pass \
  --mode ocr --model granite-docling --fallback-model unlimited-ocr-2 \
  --format images --quality-report --page-markers
```

In this example, Granite processes the document. Unlimited-OCR 2 reads only those pages that show signs of missing text. The second model downloads the first time it is needed.

In automatic mode, the second model can also review pages where Docling without OCR or Apple Vision recovered useful but potentially incomplete content. If a reading fails or returns no content, the program tries the next available method first.

Open the report in `second-pass/reports/with-images/`. The **Segunda lectura** section lists each page the program tried to recover and the outcome.

- If Granite or SmolDocling keeps repeating a single line at the same position, the converter can stop that reading early and send the page to the second model. This requires `--fallback-model`.
- When the second model recovers the full text of an omitted header or footer, the report records the recovery under **Segunda lectura** and clears the warning.
- The program can add missing paragraphs at the beginning or end of a page or recover text from an empty page or one stuck in a loop. It preserves images from the first pass. When the improvement is uncertain, it keeps the first reading.
- If the second model fails, the program saves the first reading of the affected pages. Repeat the command to retry the pending blocks.

## How good is the OCR?

The [1.0.0 evaluation](EVALUACION.md) covers 60 fictional Spanish pages and scores body text, margins, numeric cells and critical data separately. It includes direct runs of Docling and both quality modes of maehr/pdf2md. After installation, run `python benchmarks/replay.py` from this repository to reproduce the scores without downloading models. The tests below focus on choosing a visual OCR model.

### Local test in Spanish

We converted three one-page PDFs with `--mode ocr` on a **16 GB M4**. The batch included the science worksheet, a letter and a tilted, low-contrast receipt. Timing covers the complete batch, including model loading and both Markdown versions, with downloads excluded.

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

Run `pdf2md-ocr --help` for the full list of options. Add `--verbose` to the conversion command for error details.

- **Command missing.** Activate the environment with `source .venv/bin/activate` or run `.venv/bin/pdf2md-ocr --help`.
- **Download fails.** Check your connection and disk space. Run `unset HF_HUB_OFFLINE` and retry the conversion. If layout models are missing, follow the [offline preparation steps](#prepare-for-offline-use).
- **Metal or memory error.** Run `pdf2md-ocr --doctor --model granite-docling` in Terminal. Check that Python runs natively on arm64. Close memory-intensive apps and try `--model granite-docling --pages 1`.
- **Progress was not reused.** Check that you kept the same output folder, page selection, block size and options, without `--force`. If the first block was interrupted, there are no saved pages yet.
- **“Sin revisión previa” appears.** Choose another output folder to generate a report for an older conversion and preserve your edits.

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE). Dependencies and downloaded models retain their own licenses.
