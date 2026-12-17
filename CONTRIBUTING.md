# Contributing

Bug reports and pull requests are welcome in English or Spanish.

## Report a problem

Include the version from `pdf2md-ocr --version`, your macOS and Python versions, the command you ran and the behavior you expected. Review `--doctor` and `--verbose` output before sharing it. Remove private file paths and names. Use synthetic data to reproduce a conversion problem.

## Run the tests

The fast tests use Python 3.12 and Rich. They mock OCR and run without a GPU, model download or access to your PDFs. Run the following from the repository root in a separate test environment.

```sh
python3.12 -m venv .venv-test
source .venv-test/bin/activate
python -m pip install 'rich>=15,<16'
python -m pip install --no-deps -e .
python -m unittest discover -s tests -v
pdf2md-ocr --input examples/sample.pdf --dry-run
deactivate
```

## Verify OCR on a Mac

Follow the [installation guide](README.md) or [guía en español](README.es.md), then use `python -m pip install -e .` or `uv pip install -e .` in the full environment to pick up code edits.

```sh
pdf2md-ocr --doctor
pdf2md-ocr --input examples/sample.pdf --output output_markdown/check
pdf2md-ocr --input examples/sample.pdf --output output_markdown/check --verbose
```

Compare `output_markdown/check/text/sample.md` with [the reference](examples/sample.md). Check the three rows of measurements and verify the embedded illustration in the other format. The second run should report zero pending jobs.

## Submit a change

Add a regression test for bug fixes. Keep the two READMEs in sync for user-facing changes. Review `git diff --cached` and keep local documents, model files, logs and generated outputs out of the commit.
