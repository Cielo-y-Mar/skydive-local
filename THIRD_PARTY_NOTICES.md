# Third-party notices

This project builds on and interoperates with third-party components. Model
weights and prebuilt executables are not redistributed in this repository;
obtain them from their upstream sources and comply with their licenses.

- **llama.cpp / llama.cpp-omni fork** — MIT-licensed llama.cpp inference project
  and the Omni fork used to serve MiniCPM-o audio/vision/duplex. Review the
  fork's LICENSE before redistributing compiled binaries. The reference fork
  commit used for local development: `de250a9`.
- **MiniCPM-o 5.5** — model weights and tokenizer are subject to their own
  upstream model license and acceptable-use terms. Download from the official
  model publisher.
- **RapidOCR / PaddleOCR models** — used for on-screen text grounding via
  `rapidocr_onnxruntime`; see upstream licenses for the package and bundled
  ONNX models. The package is installed from requirements, not vendored here.
- **Python packages** — `mss`, `Pillow`, `numpy`, `websockets`,
  `rapidocr_onnxruntime`, `onnxruntime`, `opencv-python`, `pyclipper`,
  `shapely`, `PyYAML` each retain their upstream licenses.
- **DeepSeek API** — optional; not required for local operation. API usage is
  subject to the provider's terms.

The MITNC-1.0 license in this repository applies only to the original source
code in this repository, not to third-party models, binaries, or upstream code.
License text adapted from the-shop/mitnc v1.0:
https://github.com/the-shop/mitnc/blob/v1.0/LICENSE
