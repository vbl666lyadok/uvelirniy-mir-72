#!/usr/bin/env python3
"""Create cached transparent product photos; retain original RGB and files."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import tempfile
import time

import numpy as np
from PIL import Image, ImageOps
from photo_review import approved

PIPELINE_VERSION = "alpha-only-v1"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ROOT = Path(__file__).resolve().parent.parent
Image.MAX_IMAGE_PIXELS = 24_000_000


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".photo-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def cutout(source: Image.Image, session, override: Image.Image | None = None) -> tuple[Image.Image, dict]:
    """Use only the predicted alpha; never use synthesized foreground colors."""
    original = ImageOps.exif_transpose(source).convert("RGBA")
    rgb = original.convert("RGB")
    mask = np.asarray((override if override is not None else session.predict(rgb)[0]).convert("L")).copy()
    if mask.shape != (original.height, original.width):
        raise ValueError("Mask dimensions differ from the original")
    # Opaque interiors must not pick up the site's background color.
    mask[mask >= 240] = 255
    mask[mask <= 5] = 0
    mask = np.minimum(mask, np.asarray(original.getchannel("A")))
    foreground = float(np.mean(mask > 127))
    if foreground < 0.002 or foreground > 0.995:
        raise ValueError(f"Unusable mask: foreground fraction {foreground:.4f}")
    result = original.copy()
    result.putalpha(Image.fromarray(mask))
    if not np.array_equal(np.asarray(result)[:, :, :3], np.asarray(original)[:, :, :3]):
        raise ValueError("Original RGB pixels were modified")
    return result, {
        "width": result.width, "height": result.height,
        "foreground_fraction": round(foreground, 4),
        "rgb_changed_pixels": 0,
    }


class Processor:
    def __init__(self, source: Path, output: Path, model: str, cache: Path, masks: Path | None = None, policy: Path | None = None):
        self.source, self.output, self.model = source.resolve(), output.resolve(), model
        self.masks = masks
        self.policy = policy
        if self.source == self.output or self.source in self.output.parents:
            raise ValueError("Output must be separate from the originals directory")
        os.environ.setdefault("REMBG_HOME", str(cache.resolve()))
        os.environ.setdefault("OMP_NUM_THREADS", "2")
        self.session = None
        self.output.mkdir(parents=True, exist_ok=True)

    def scan(self, only: set[str] | None = None) -> dict:
        manifest_path = self.output / "manifest.json"
        try:
            old = json.loads(manifest_path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            old = {"photos": {}}
        try:
            mask_sources = json.loads((self.masks / "sources.json").read_text()) if self.masks else {}
        except (FileNotFoundError, json.JSONDecodeError):
            mask_sources = {}
        policy = json.loads(self.policy.read_text()) if self.policy else {}
        keep_original = policy.get('keep_original', [])
        if not isinstance(keep_original, list) or not all(isinstance(name, str) for name in keep_original):
            raise ValueError('Photo policy keep_original must be a list of filenames')
        product_photos = policy.get('product_photos')
        if product_photos is not None and (not isinstance(product_photos, list) or not all(isinstance(name, str) for name in product_photos)):
            raise ValueError('Photo policy product_photos must be a list of filenames')
        photos, errors, originals = {}, {}, []
        processed = cached = 0
        files = sorted(p for p in self.source.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS)
        for path in files:
            if path.name in keep_original or (product_photos is not None and path.name not in product_photos):
                originals.append(path.name)
                continue
            if only and path.name not in only:
                if path.name in old.get("photos", {}):
                    photos[path.name] = old["photos"][path.name]
                continue
            started = time.monotonic()
            try:
                data = path.read_bytes()
                if len(data) > 50_000_000:
                    raise ValueError("Image exceeds 50 MB")
                mask_path = self.masks / (path.name + ".png") if self.masks else None
                reviewed_source = mask_sources.get(path.name, {}).get("source_sha256")
                mask_matches = reviewed_source == hashlib.sha256(data).hexdigest()
                mask_data = mask_path.read_bytes() if mask_matches and mask_path and mask_path.is_file() else b""
                signature = hashlib.sha256(data + f"{self.model}:{PIPELINE_VERSION}".encode() + mask_data).hexdigest()
                previous = old.get("photos", {}).get(path.name, {})
                if previous.get("signature") == signature and (self.output / previous["file"]).is_file():
                    photos[path.name] = previous
                    cached += 1
                    continue
                if not mask_data and self.session is None:
                    from rembg import new_session
                    self.session = new_session(self.model, providers=["CPUExecutionProvider"])
                with Image.open(io.BytesIO(data)) as source:
                    override = Image.open(io.BytesIO(mask_data)) if mask_data else None
                    result, stats = cutout(source, self.session, override)
                    profile = source.info.get("icc_profile")
                filename = f"{path.stem}-{signature[:12]}.png"
                buffer = io.BytesIO()
                result.save(buffer, format="PNG", icc_profile=profile, optimize=True)
                atomic_write(self.output / filename, buffer.getvalue())
                photos[path.name] = {"file": filename, "signature": signature, "mask_override": bool(mask_data), **stats}
                processed += 1
                print(f"OK {path.name}: {time.monotonic() - started:.1f}s", flush=True)
            except Exception as error:
                # Do not publish a stale or damaged cutout for an updated source.
                errors[path.name] = str(error)
                print(f"ERROR {path.name}: {error}", flush=True)
        pending = [name for name, record in photos.items() if not approved(name, record, policy, self.output)]
        manifest = {"pipeline": PIPELINE_VERSION, "model": self.model, "photos": photos, "originals": originals, "pending_review": pending, "errors": errors}
        serialized = json.dumps(manifest, ensure_ascii=True, indent=2).encode()
        if not manifest_path.exists() or manifest_path.read_bytes() != serialized:
            atomic_write(manifest_path, serialized)
            mapping = {name: f"assets/products-cutout/{info['file']}" for name, info in photos.items() if name not in pending}
            atomic_write(self.output / "manifest.js", ("window.PRODUCT_PHOTOS = " + json.dumps(mapping, ensure_ascii=True) + ";\n").encode())
        summary = {"processed": processed, "cached": cached, "available": len(photos)-len(pending), "pending_review": len(pending), "errors": errors}
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "preview/assets/products")
    parser.add_argument("--output", type=Path, default=ROOT / "preview/assets/products-cutout")
    parser.add_argument("--model", default="birefnet-general-lite")
    parser.add_argument("--model-cache", type=Path, default=ROOT / ".cache/photos")
    parser.add_argument("--masks", type=Path, default=ROOT / "photo-worker/masks", help="Optional reviewed alpha masks, named <original-filename>.png")
    parser.add_argument("--only", nargs="+", help="Optional exact filenames for a trial")
    parser.add_argument("--policy", type=Path, default=ROOT / "photo-worker/photo-policy.json", help="Photos whose original background must be preserved")
    parser.add_argument("--watch", action="store_true", help="Process new/changed files repeatedly")
    parser.add_argument("--interval", type=float, default=15)
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("--interval must be at least 1 second")
    processor = Processor(args.input, args.output, args.model, args.model_cache, args.masks, args.policy)
    stopping = False
    def stop(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while not stopping:
        result = processor.scan(set(args.only) if args.only else None)
        if not args.watch:
            return 1 if result["errors"] else 0
        deadline = time.monotonic() + args.interval
        while not stopping and time.monotonic() < deadline:
            time.sleep(min(0.5, max(0, deadline - time.monotonic())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
