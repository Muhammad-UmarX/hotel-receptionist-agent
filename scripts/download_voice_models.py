"""
Download local voice models into ./models/:
  1. faster-whisper 'base.en' (CTranslate2 INT8) -> models/whisper/
  2. Kokoro-82M ONNX v1.0 (kokoro-v1.0.onnx + voices-v1.0.bin) -> models/kokoro/

Safe to re-run: skips files already downloaded.
"""

from __future__ import annotations

import os
import sys
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WHISPER_DIR = PROJECT_ROOT / "models" / "whisper"
KOKORO_DIR = PROJECT_ROOT / "models" / "kokoro"

KOKORO_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}


def download_file(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 1_000_000:
        print(f"  [SKIP] {dest.name} already exists ({dest.stat().st_size / 1_048_576:.1f} MB)")
        return

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"  [GET]  Downloading {dest.name} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "hotel-receptionist-agent/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as out:
        total = int(resp.headers.get("Content-Length", "0"))
        downloaded = 0
        last_pct = -1
        while True:
            chunk = resp.read(1024 * 256)
            if not chunk:
                break
            out.write(chunk)
            downloaded += len(chunk)
            if total > 0:
                pct = int(downloaded * 100 / total)
                if pct >= last_pct + 20:
                    print(f"         {dest.name}: {pct}% ({downloaded / 1_048_576:.1f} / {total / 1_048_576:.1f} MB)", flush=True)
                    last_pct = pct
    tmp.replace(dest)
    print(f"  [OK]   Saved {dest} ({dest.stat().st_size / 1_048_576:.1f} MB)")


def download_whisper(model_size: str = "base.en") -> None:
    WHISPER_DIR.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(WHISPER_DIR))
    print(f"[1/2] Downloading faster-whisper model '{model_size}' into {WHISPER_DIR} ...")
    from faster_whisper import WhisperModel

    WhisperModel(model_size, device="cpu", compute_type="int8", download_root=str(WHISPER_DIR))
    print(f"  [OK]   Whisper '{model_size}' ready.")


def download_kokoro() -> None:
    print(f"[2/2] Downloading Kokoro-82M ONNX files into {KOKORO_DIR} ...")
    for fname, url in KOKORO_FILES.items():
        download_file(url, KOKORO_DIR / fname)
    print("  [OK]   Kokoro-82M ready.")


def main() -> None:
    model_size = sys.argv[1] if len(sys.argv) > 1 else os.getenv("WHISPER_MODEL_SIZE", "base.en")
    download_whisper(model_size)
    download_kokoro()
    print("\nAll local voice models downloaded successfully.")


if __name__ == "__main__":
    main()
