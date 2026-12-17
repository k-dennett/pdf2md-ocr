# Changelog

## 0.1.0 — 2026-12-17

First public release for Apple Silicon Macs running macOS 14 or later and Python 3.12.

- Convert a PDF or a folder tree with Docling and Unlimited-OCR 2 on MLX.
- Generate text and embedded-image Markdown in one OCR pass.
- Select page ranges with `--pages` and preview the work with `--dry-run`.
- Detect changed PDFs by SHA-256, fill missing formats and support explicit regeneration with `--force`.
- Check Python, Metal, installed packages and cached weights with `--doctor`.
- Track progress, continue after individual PDF errors and reveal diagnostics with `--verbose`.
- Include a one-page Spanish sample, real Markdown output, bilingual installation guides and automated tests.
