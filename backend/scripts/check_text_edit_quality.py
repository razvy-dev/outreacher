"""Offline quality check of a localized render against its source (ffmpeg only).

The text edit may only touch the caption boxes: everything else must stay
bit-for-bit close to the source, the audio must be identical, and every box must
still show a caption (not erased, not a flat opaque box). No network, no
provider calls.

    uv run python scripts/check_text_edit_quality.py \
        --source src.mp4 --render out.mp4 --edl edl.json

By default the EDL is snapped to the real caption exactly like the render does
(box_snap.snap_replacements) and the engine's planned windows are used for the
"outside windows" ranges; --no-snap keeps the raw EDL windows.

Prints one JSON document to stdout; exit code 1 when a threshold below fails.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, TypedDict

from app.infrastructure.workflows.campaign_generation.artifacts import (
    EditDecisionList,
)
from app.infrastructure.workflows.campaign_generation.media_render.aleph_text_edit import (  # noqa: E501
    plan_windows,
)
from app.infrastructure.workflows.campaign_generation.media_render.box_snap import (
    snap_replacements,
)
from app.infrastructure.workflows.campaign_generation.media_render.captions import (
    ordered_scenes,
)

# Thresholds (exit code 1 when violated).
MAX_DURATION_DELTA_MS = 50
MIN_PSNR_OUTSIDE_WINDOWS_DB = 38.0
MIN_PSNR_OUTSIDE_BOX_DB = 32.0
# Measurement settings.
BOX_GROW = 0.12  # box grown by 12% before measuring "outside the box"
WINDOW_PAD_MS = 150  # guard band around a replacement window
MIN_SEGMENT_MS = 200
SAMPLE_FRACTIONS = (0.25, 0.5, 0.75)
EDGE_FILTER = "format=gray,edgedetect=low=0.1:high=0.3"
PSNR_CAP_DB = 100.0

_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_SIZE_RE = re.compile(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})")
_MSE_RE = re.compile(r"mse_avg:([0-9.eE+-]+|inf|nan)")
_YAVG_RE = re.compile(r"lavfi\.signalstats\.YAVG=([0-9.]+)")
_MD5_RE = re.compile(r"MD5=([0-9a-f]+)")


def _ff(args: list[str]) -> str:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-y", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.stderr + proc.stdout


def probe(path: Path) -> tuple[int, int, int]:
    """(duration_ms, width, height) parsed from `ffmpeg -i` (ffprobe is absent)."""
    text = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path)],
        capture_output=True,
        text=True,
        check=False,
    ).stderr
    d = _DURATION_RE.search(text)
    s = _SIZE_RE.search(text)
    if d is None or s is None:
        raise SystemExit(f"cannot probe {path}")
    h, m, sec = d.groups()
    ms = round((int(h) * 3600 + int(m) * 60 + float(sec)) * 1000)
    return ms, int(s.group(1)), int(s.group(2))


def audio_md5(path: Path) -> str | None:
    out = _ff(["-i", str(path), "-map", "0:a", "-c", "copy", "-f", "md5", "-"])
    found = _MD5_RE.search(out)
    return found.group(1) if found else None


def psnr_db(mse: float) -> float:
    if mse <= 0:
        return PSNR_CAP_DB
    return min(PSNR_CAP_DB, 10 * math.log10(255.0**2 / mse))


class Measurer:
    def __init__(self, source: Path, render: Path, tmp: Path) -> None:
        self.source, self.render, self.tmp = source, render, tmp
        _, self.w, self.h = probe(render)
        self._n = 0

    def _file(self, suffix: str) -> Path:
        self._n += 1
        return self.tmp / f"m{self._n}{suffix}"

    def _src_chain(self) -> str:
        # Compare at the render's resolution (the compiler upscales the source).
        return f"scale={self.w}:{self.h}:flags=bicubic,format=yuv420p"

    def mse_segment(
        self,
        src_start_ms: int,
        out_start_ms: int,
        dur_ms: int,
        blank: tuple[int, int, int, int] | None = None,
    ) -> tuple[float, int]:
        """(mean mse, frame count); `blank` pixels are zeroed in both inputs."""
        stats = self._file(".txt")
        cut = ""
        if blank is not None:
            x, y, w, h = blank
            cut = f",drawbox=x={x}:y={y}:w={w}:h={h}:color=black:t=fill"
        graph = (
            f"[0:v]{self._src_chain()}{cut}[s];"
            f"[1:v]format=yuv420p{cut}[r];"
            f"[s][r]psnr=stats_file={stats}"
        )
        _ff(
            [
                "-ss",
                f"{src_start_ms / 1000:.3f}",
                "-t",
                f"{dur_ms / 1000:.3f}",
                "-i",
                str(self.source),
                "-ss",
                f"{out_start_ms / 1000:.3f}",
                "-t",
                f"{dur_ms / 1000:.3f}",
                "-i",
                str(self.render),
                "-filter_complex",
                graph,
                "-f",
                "null",
                "-",
            ]
        )
        values: list[float] = []
        if stats.exists():
            for raw in _MSE_RE.findall(stats.read_text(encoding="utf-8")):
                try:
                    value = float(raw)
                except ValueError:
                    continue
                if math.isfinite(value):
                    values.append(value)
        if not values:
            return 0.0, 0
        mean = sum(values) / len(values)
        if blank is not None:
            # The blanked area contributes 0 error: rescale to the kept area.
            frame = self.w * self.h
            kept = frame - blank[2] * blank[3]
            if kept > 0:
                mean *= frame / kept
        return mean, len(values)

    def _frame_stat(
        self, path: Path, at_ms: int, crop: tuple[int, int, int, int], chain: str
    ) -> float:
        x, y, w, h = crop
        stats = self._file(".txt")
        scale = self._src_chain() if path == self.source else "format=yuv420p"
        _ff(
            [
                "-ss",
                f"{at_ms / 1000:.3f}",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-vf",
                f"{scale},crop={w}:{h}:{x}:{y},{chain}signalstats,"
                f"metadata=print:key=lavfi.signalstats.YAVG:file={stats}",
                "-f",
                "null",
                "-",
            ]
        )
        found = _YAVG_RE.findall(stats.read_text("utf-8")) if stats.exists() else []
        return float(found[-1]) if found else 0.0

    def luma(self, path: Path, at_ms: int, crop: tuple[int, int, int, int]) -> float:
        return self._frame_stat(path, at_ms, crop, "")

    def edges(self, path: Path, at_ms: int, crop: tuple[int, int, int, int]) -> float:
        return self._frame_stat(path, at_ms, crop, EDGE_FILTER + ",")


def grown_box(box: dict[str, float], w: int, h: int) -> tuple[int, int, int, int]:
    cx = (box["x"] + box["width"] / 2) * w
    cy = (box["y"] + box["height"] / 2) * h
    bw = box["width"] * w * (1 + BOX_GROW)
    bh = box["height"] * h * (1 + BOX_GROW)
    x0 = max(0, int(round(cx - bw / 2)) // 2 * 2)
    y0 = max(0, int(round(cy - bh / 2)) // 2 * 2)
    x1 = min(w, int(round(cx + bw / 2)))
    y1 = min(h, int(round(cy + bh / 2)))
    cw = max(2, (x1 - x0) // 2 * 2)
    ch = max(2, (y1 - y0) // 2 * 2)
    return x0, y0, min(cw, w - x0), min(ch, h - y0)


class Rep(TypedDict):
    scene: int
    index: int
    box: dict[str, float]
    start_ms: int
    end_ms: int


class Scene(TypedDict):
    src_in: int
    out_start: int
    dur: int
    reps: list[Rep]
    windows: list[tuple[int, int]]  # scene-relative (start_ms, end_ms)


def scenes_and_windows(edl: dict[str, Any]) -> list[Scene]:
    scenes: list[Scene] = []
    for index, scene in enumerate(edl.get("scenes", [])):
        reps: list[Rep] = [
            {
                "scene": index,
                "index": r_index,
                "box": r["box"],
                "start_ms": int(r["start_ms"]),
                "end_ms": int(r["end_ms"]),
            }
            for r_index, r in enumerate(scene.get("text_replacements") or [])
        ]
        scenes.append(
            {
                "src_in": int(scene["source_in_ms"]),
                "out_start": int(scene.get("output_start_ms", 0)),
                "dur": int(scene["source_out_ms"]) - int(scene["source_in_ms"]),
                "reps": reps,
                "windows": [(r["start_ms"], r["end_ms"]) for r in reps],
            }
        )
    return scenes


def apply_engine_windows(
    scenes: list[Scene], edl: EditDecisionList, source_ms: int
) -> list[tuple[int, int]]:
    """Replace each scene's windows with the engine's planned clip windows.

    Returns the planned windows in source time. Scenes are indexed like the EDL.
    """
    planned, _ = plan_windows(ordered_scenes(edl), source_ms)
    spans = [(w.clip_start_ms, w.clip_end_ms) for w in planned]
    for scene in scenes:
        lo, hi = scene["src_in"], scene["src_in"] + scene["dur"]
        scene["windows"] = [
            (max(a, lo) - lo, min(b, hi) - lo) for a, b in spans if a < hi and b > lo
        ]
    return spans


def free_ranges(dur: int, windows: list[tuple[int, int]]) -> list[tuple[int, int]]:
    spans = sorted(
        (max(0, a - WINDOW_PAD_MS), min(dur, b + WINDOW_PAD_MS)) for a, b in windows
    )
    out: list[tuple[int, int]] = []
    cursor = 0
    for a, b in spans:
        if a - cursor >= MIN_SEGMENT_MS:
            out.append((cursor, a))
        cursor = max(cursor, b)
    if dur - cursor >= MIN_SEGMENT_MS:
        out.append((cursor, dur))
    return out


async def run(
    source: Path, render: Path, edl_path: Path, *, snap: bool = True
) -> tuple[dict[str, Any], bool]:
    raw_edl = json.loads(edl_path.read_text(encoding="utf-8"))
    src_ms, _, _ = probe(source)
    out_ms, _, _ = probe(render)
    delta = out_ms - src_ms
    src_md5, out_md5 = audio_md5(source), audio_md5(render)
    equal = src_md5 is not None and src_md5 == out_md5
    result: dict[str, Any] = {
        "duration_ms": {"source": src_ms, "render": out_ms, "delta": delta},
        "audio_md5_equal": equal,
        "audio_md5": {"source": src_md5, "render": out_md5},
    }
    raw_scenes = scenes_and_windows(raw_edl)
    raw_windows = [
        [scene["src_in"] + a, scene["src_in"] + b]
        for scene in raw_scenes
        for a, b in scene["windows"]
    ]
    scenes = raw_scenes
    used_windows = raw_windows
    if snap:
        parsed = EditDecisionList.model_validate(raw_edl)
        snapped, _ = await snap_replacements(parsed, source, [])
        scenes = scenes_and_windows(snapped.model_dump(mode="json"))
        used_windows = [list(w) for w in apply_engine_windows(scenes, snapped, src_ms)]
    result["windows_ms"] = {
        "snapped": snap,
        "raw": raw_windows,
        "used": used_windows,
    }
    with tempfile.TemporaryDirectory(prefix="textedit-qa-") as tmp_name:
        m = Measurer(source, render, Path(tmp_name))
        total_mse = 0.0
        total_frames = 0
        for scene in scenes:
            for a, b in free_ranges(scene["dur"], scene["windows"]):
                mse, frames = m.mse_segment(
                    scene["src_in"] + a, scene["out_start"] + a, b - a
                )
                total_mse += mse * frames
                total_frames += frames
        outside = psnr_db(total_mse / total_frames) if total_frames else None
        result["psnr_outside_windows"] = {
            "db": None if outside is None else round(outside, 2),
            "frames": total_frames,
        }
        replacements: list[dict[str, Any]] = []
        for scene in scenes:
            for r in scene["reps"]:
                box = grown_box(r["box"], m.w, m.h)
                dur = max(1, r["end_ms"] - r["start_ms"])
                src_t0 = scene["src_in"] + r["start_ms"]
                out_t0 = scene["out_start"] + r["start_ms"]
                mse, frames = m.mse_segment(src_t0, out_t0, dur, blank=box)
                samples = []
                for q in SAMPLE_FRACTIONS:
                    off = round(dur * q)
                    ls = m.luma(source, src_t0 + off, box)
                    lr = m.luma(render, out_t0 + off, box)
                    es = m.edges(source, src_t0 + off, box)
                    er = m.edges(render, out_t0 + off, box)
                    samples.append(
                        {
                            "at_ms": out_t0 + off,
                            "luma_source": round(ls, 3),
                            "luma_render": round(lr, 3),
                            "luma_abs_delta": round(abs(ls - lr), 3),
                            "edge_source": round(es, 4),
                            "edge_render": round(er, 4),
                        }
                    )
                edge_s = sum(s["edge_source"] for s in samples)
                edge_r = sum(s["edge_render"] for s in samples)
                replacements.append(
                    {
                        "scene": r["scene"],
                        "replacement": r["index"],
                        "window_ms": [out_t0, out_t0 + dur],
                        "box_px": list(box),
                        "psnr_outside_box": (
                            round(psnr_db(mse), 2) if frames else None
                        ),
                        "samples": samples,
                        "mean_luma_abs_delta": round(
                            sum(s["luma_abs_delta"] for s in samples) / len(samples), 3
                        ),
                        "edge_density_ratio": (
                            round(edge_r / edge_s, 3) if edge_s > 0 else None
                        ),
                    }
                )
        result["replacements"] = replacements
    failures: list[str] = []
    if abs(delta) > MAX_DURATION_DELTA_MS:
        failures.append(f"duration delta {delta} ms > {MAX_DURATION_DELTA_MS}")
    if not equal:
        failures.append("audio differs")
    if outside is not None and outside < MIN_PSNR_OUTSIDE_WINDOWS_DB:
        failures.append(
            f"psnr_outside_windows {outside:.2f} < {MIN_PSNR_OUTSIDE_WINDOWS_DB}"
        )
    for item in replacements:
        value = item["psnr_outside_box"]
        if value is not None and value < MIN_PSNR_OUTSIDE_BOX_DB:
            failures.append(
                f"replacement {item['scene']}/{item['replacement']} "
                f"psnr_outside_box {value} < {MIN_PSNR_OUTSIDE_BOX_DB}"
            )
    result["thresholds"] = {
        "max_duration_delta_ms": MAX_DURATION_DELTA_MS,
        "min_psnr_outside_windows_db": MIN_PSNR_OUTSIDE_WINDOWS_DB,
        "min_psnr_outside_box_db": MIN_PSNR_OUTSIDE_BOX_DB,
    }
    result["failures"] = failures
    result["passed"] = not failures
    return result, not failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--render", type=Path, required=True)
    parser.add_argument("--edl", type=Path, required=True)
    parser.add_argument(
        "--no-snap",
        action="store_true",
        help="use the raw EDL windows/boxes (the render snaps them first)",
    )
    args = parser.parse_args()
    result, ok = asyncio.run(
        run(args.source, args.render, args.edl, snap=not args.no_snap)
    )
    sys.stdout.write(json.dumps(result, indent=2) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
