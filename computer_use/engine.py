"""Computer-use loop engine: screenshot -> decide -> act -> verify.

The engine provides the mechanical loop; the *decision* (what to click/type)
is supplied by a vision-capable model via the `decide` callback or CLI mode.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import capture, dpi, input as inp, window


@dataclass
class StepResult:
    step: int
    action: str
    screenshot_path: str | None = None
    success: bool = True
    error: str | None = None
    elapsed_ms: float = 0.0


@dataclass
class LoopConfig:
    max_steps: int = 20
    step_delay: float = 0.5          # seconds between steps
    screenshot_dir: str = "screenshots"
    save_screenshots: bool = True
    dry_run: bool = False            # if True, log actions but don't execute


class ComputerUseEngine:
    """Orchestrates the computer-use loop."""

    def __init__(self, config: LoopConfig | None = None):
        self.config = config or LoopConfig()
        dpi.set_dpi_awareness()
        self._step_count = 0
        self._history: list[StepResult] = []
        self._running = False

    @property
    def history(self) -> list[StepResult]:
        return list(self._history)

    def screenshot(self, region: tuple[int, int, int, int] | None = None,
                   save: bool = True) -> Path | None:
        """Take a screenshot, optionally save to disk."""
        img = capture.grab(region)
        if save and self.config.save_screenshots:
            self._step_count += 1
            path = Path(self.config.screenshot_dir) / f"step_{self._step_count:03d}.png"
            return capture.save(img, path)
        return None

    def act(self, action: str, **kwargs) -> StepResult:
        """Execute a single action. Returns StepResult."""
        start = time.perf_counter()
        self._step_count += 1
        result = StepResult(step=self._step_count, action=action)

        if self.config.dry_run:
            result.success = True
            result.elapsed_ms = (time.perf_counter() - start) * 1000
            self._history.append(result)
            return result

        try:
            if action == "click":
                inp.click(kwargs.get("x"), kwargs.get("y"),
                          button=kwargs.get("button", "left"),
                          double=kwargs.get("double", False))
            elif action == "double_click":
                inp.click(kwargs["x"], kwargs["y"], double=True)
            elif action == "right_click":
                inp.click(kwargs["x"], kwargs["y"], button="right")
            elif action == "move":
                inp.move_to(kwargs["x"], kwargs["y"])
            elif action == "drag":
                inp.drag(kwargs["x1"], kwargs["y1"], kwargs["x2"], kwargs["y2"],
                         duration=kwargs.get("duration", 0.4))
            elif action == "scroll":
                inp.scroll(kwargs.get("amount", 3),
                           kwargs.get("x"), kwargs.get("y"))
            elif action == "type":
                inp.type_text(kwargs["text"], interval=kwargs.get("interval", 0.02))
            elif action == "key":
                inp.press_keys(kwargs["key"])
            elif action == "hotkey":
                inp.press_keys(*kwargs["keys"])
            elif action == "wait":
                time.sleep(kwargs.get("seconds", 1.0))
            elif action == "activate_window":
                hwnd = kwargs.get("hwnd") or window.find_window(kwargs["title"])
                if hwnd is None:
                    raise ValueError(f"Window not found: {kwargs}")
                window.activate(hwnd)
            else:
                raise ValueError(f"Unknown action: {action}")

            time.sleep(self.config.step_delay)
        except Exception as e:
            result.success = False
            result.error = str(e)

        # Take post-action screenshot
        if self.config.save_screenshots:
            img = capture.grab()
            path = Path(self.config.screenshot_dir) / f"step_{self._step_count:03d}_after.png"
            capture.save(img, path)
            result.screenshot_path = str(path)

        result.elapsed_ms = (time.perf_counter() - start) * 1000
        self._history.append(result)
        return result

    def run_loop(self, decide: Callable[[int, list[StepResult]], dict | None],
                 goal: str = "") -> list[StepResult]:
        """Run the loop until `decide` returns None or max_steps reached.

        `decide(step_number, history)` should return an action dict like
        {"action": "click", "x": 100, "y": 200} or None to stop.
        """
        self._running = True
        Path(self.config.screenshot_dir).mkdir(parents=True, exist_ok=True)

        while self._running and self._step_count < self.config.max_steps:
            # Pre-action screenshot for the decision maker
            pre_path = self.screenshot(save=True)
            if pre_path:
                # Attach to a synthetic "observe" step
                obs = StepResult(step=self._step_count, action="observe",
                                 screenshot_path=str(pre_path))
                self._history.append(obs)

            instruction = decide(self._step_count, self._history)
            if instruction is None:
                break

            self.act(**instruction)

        self._running = False
        return self._history

    def stop(self):
        self._running = False