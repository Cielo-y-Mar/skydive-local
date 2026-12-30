"""Lightweight Windows computer-use toolkit (Codex-style loop).

Core loop: screenshot -> decide (vision model) -> inject input -> verify.
Zero external dependencies beyond Pillow/mss for capture; input uses ctypes SendInput.
"""

__version__ = "0.2.0"
