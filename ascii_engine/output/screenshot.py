"""Write a native-size PNG from a rendered frame."""

from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from ._rgb import check_rgb, frame_size


def write_png(frame: bytes, destination: str | Path, *, width: int, height: int,
              overwrite: bool = False) -> Path:
    """Write packed row-major RGB24 bytes to the given PNG path without changing pixels."""
    check_rgb(frame, frame_size(width, height))
    path = Path(destination)
    if path.suffix.lower() != ".png":
        raise ValueError("Screenshot destination must end in .png")
    path.parent.mkdir(parents=True, exist_ok=True)
    with Image.frombytes("RGB", (width, height), frame) as image:
        if overwrite:
            with TemporaryDirectory(prefix=".ascii-png-", dir=path.parent) as staging:
                temporary = Path(staging) / "frame.png"
                image.save(temporary, format="PNG")
                temporary.replace(path)
        else:
            # Exclusive creation ensures an existing screenshot survives concurrent writers.
            with path.open("xb") as stream:
                try:
                    image.save(stream, format="PNG")
                except BaseException:
                    stream.close()
                    path.unlink()
                    raise
    return path
