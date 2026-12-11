import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from media_optimizer import compress_image, compress_video

RAW_MEDIA = ROOT / "raw_media"
WEB_READY = ROOT / "web_ready"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


def main() -> int:
    if not RAW_MEDIA.is_dir():
        print(f"Input directory not found: {RAW_MEDIA}", file=sys.stderr)
        return 2

    WEB_READY.mkdir(parents=True, exist_ok=True)
    failures = 0
    supported = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
    files = sorted(
        path
        for path in RAW_MEDIA.rglob("*")
        if path.is_file() and path.suffix.lower() in supported
    )
    for source in files:
        extension = source.suffix.lower()
        destination_dir = WEB_READY / source.relative_to(RAW_MEDIA).parent
        destination_dir.mkdir(parents=True, exist_ok=True)
        try:
            source_bytes = source.read_bytes()
            if extension in IMAGE_EXTENSIONS:
                output_bytes, _, output_extension = compress_image(source_bytes)
            else:
                output_bytes, _, output_extension = compress_video(source_bytes)
                if output_bytes is source_bytes:
                    output_extension = extension
                    print(f"Preserving original video container for {source.name}")

            destination = destination_dir / f"{source.stem}{output_extension}"
            destination.write_bytes(output_bytes)
            print(f"{source.relative_to(RAW_MEDIA)} -> {destination.relative_to(WEB_READY)}")
        except (OSError, ValueError) as exc:
            failures += 1
            print(f"Could not process {source.relative_to(RAW_MEDIA)}: {exc}", file=sys.stderr)

    if not files:
        print(f"No files found in {RAW_MEDIA}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
