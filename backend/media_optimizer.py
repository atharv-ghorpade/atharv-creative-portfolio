import io
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

logger = logging.getLogger(__name__)
MAX_VIDEO_FALLBACK_BYTES = 50_000_000
VIDEO_OPTIMIZED_MARKER = b"atharv-portfolio-optimized-v1"


def is_optimized_video(file_bytes: bytes) -> bool:
    return VIDEO_OPTIMIZED_MARKER in file_bytes


def compress_image(
    file_bytes: bytes,
    max_width: int = 1920,
    quality: int = 82,
) -> tuple[bytes, str, str]:
    with Image.open(io.BytesIO(file_bytes)) as source:
        image = ImageOps.exif_transpose(source)
        has_alpha = "A" in image.getbands() or "transparency" in image.info
        image = image.convert("RGBA" if has_alpha else "RGB")
        if image.width > max_width:
            height = max(1, round(image.height * max_width / image.width))
            image = image.resize((max_width, height), Image.Resampling.LANCZOS)

        output = io.BytesIO()
        image.save(output, format="WEBP", quality=quality, method=6)
    return output.getvalue(), "image/webp", ".webp"


def compress_video(
    file_bytes: bytes,
    max_height: int = 1080,
    crf: int = 26,
) -> tuple[bytes, str, str]:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        logger.warning("ffmpeg is unavailable; preserving the uploaded video")
        return _video_fallback(file_bytes)

    try:
        with tempfile.TemporaryDirectory(prefix="portfolio-video-") as directory:
            input_path = Path(directory) / "input-video"
            output_path = Path(directory) / "optimized.mp4"
            input_path.write_bytes(file_bytes)
            subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-i",
                    str(input_path),
                    "-vf",
                    f"scale=-2:'min({max_height},ih)'",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    str(crf),
                    "-movflags",
                    "+faststart",
                    "-metadata",
                    "comment=atharv-portfolio-optimized-v1",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    str(output_path),
                ],
                check=True,
                capture_output=True,
                timeout=180,
            )
            optimized = output_path.read_bytes()
            if not optimized:
                raise OSError("ffmpeg produced an empty output file")
            if len(optimized) > MAX_VIDEO_FALLBACK_BYTES:
                return _video_fallback(file_bytes)
            return optimized, "video/mp4", ".mp4"
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("Video compression failed; preserving the uploaded video: %s", exc)
        return _video_fallback(file_bytes)


def _video_fallback(file_bytes: bytes) -> tuple[bytes, str, str]:
    if len(file_bytes) > MAX_VIDEO_FALLBACK_BYTES:
        raise ValueError("Video compression failed and the original exceeds 50 MB")
    return file_bytes, "video/mp4", ".mp4"
