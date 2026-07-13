from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path


SOFFICE = Path(r"C:\Program Files\LibreOffice\program\soffice.com")
PDFTOPPM = Path(
    r"C:\Users\tulle\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\poppler\Library\bin\pdftoppm.exe"
)


def run(command: list[str]) -> None:
    completed = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if completed.stdout:
        print(completed.stdout.strip())
    if completed.stderr:
        print(completed.stderr.strip())
    if completed.returncode != 0:
        raise RuntimeError(f"command failed ({completed.returncode}): {command}")


def render(input_docx: Path, output_dir: Path) -> list[Path]:
    input_docx = input_docx.resolve(strict=True)
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    temp_root = Path(tempfile.mkdtemp(prefix="codex-docx-render-"))
    profile = temp_root / "profile"
    converted = temp_root / "converted"
    raster = temp_root / "raster"
    profile.mkdir()
    converted.mkdir()
    raster.mkdir()

    ascii_docx = temp_root / "input.docx"
    shutil.copy2(input_docx, ascii_docx)
    profile_uri = "file:///" + str(profile).replace("\\", "/")
    run([
        str(SOFFICE),
        "--headless",
        f"-env:UserInstallation={profile_uri}",
        "--convert-to",
        "pdf",
        "--outdir",
        str(converted),
        str(ascii_docx),
    ])

    pdf = converted / "input.pdf"
    if not pdf.exists() or pdf.stat().st_size == 0:
        raise RuntimeError("LibreOffice did not produce a non-empty PDF")

    run([str(PDFTOPPM), "-png", "-r", "150", str(pdf), str(raster / "page")])
    page_files = sorted(raster.glob("page-*.png"), key=lambda p: int(p.stem.split("-")[-1]))
    if not page_files:
        raise RuntimeError("Poppler did not produce page PNGs")

    shutil.copy2(pdf, output_dir / f"{input_docx.stem}.pdf")
    copied = []
    for page in page_files:
        target = output_dir / page.name
        shutil.copy2(page, target)
        copied.append(target)
    print(f"rendered_pages={len(copied)}")
    print(f"qa_dir={output_dir}")
    return copied


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_docx", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    render(args.input_docx, args.output_dir)


if __name__ == "__main__":
    main()
