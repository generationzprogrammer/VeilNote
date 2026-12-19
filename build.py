"""从源码构建可独立运行的 Windows 文件夹，构建目录由调用者指定。"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


def art_files():
    """仅列出界面会加载的图像。额外文件和其他目录均不参与打包。"""
    from veilnote.motion import COUNT

    yield from map(Path, ("home.png", "girl.png", "boy.png"))
    for action in ("protect", "restore"):
        for index in range(COUNT):
            yield Path(action, f"{index:03d}.webp")


def stage_art(root, stage):
    """逐个复制限定的文件，避免将素材目录中的工作文件带进成品。"""
    from PySide6.QtGui import QImage

    from veilnote.motion import FRAME_HEIGHT, FRAME_WIDTH

    root = root.resolve(strict=True)
    files = list(art_files())
    for relative in files:
        original = root / relative
        if (
            not original.is_file()
            or original.is_symlink()
            or original.resolve() != original
            or not original.stat().st_size
        ):
            raise ValueError(f"找不到有效的本地素材文件：{relative}")
    # 构建时转换成 Qt 直接绘制的预乘像素。运行时只解压，不在动画中反复解码图片。
    output = set()
    for relative in files:
        if relative.suffix == ".png":
            shutil.copyfile(root / relative, stage / relative)
            output.add(relative)
    for action in ("protect", "restore"):
        package = Path(action + ".vframes")
        with ZipFile(stage / package, "w", compression=ZIP_DEFLATED, compresslevel=5) as archive:
            for relative in files:
                if relative.parent == Path(action):
                    frame = QImage(str(root / relative))
                    if frame.isNull() or (frame.width(), frame.height()) != (FRAME_WIDTH, FRAME_HEIGHT):
                        raise ValueError(f"无效画面尺寸：{relative}")
                    converted = frame.convertToFormat(QImage.Format_ARGB32_Premultiplied)
                    archive.writestr(relative.stem + ".argb", bytes(converted.constBits()))
        output.add(package)
    return output


def build(destination, art=None):
    from PySide6.QtWidgets import QApplication

    from veilnote.style import icon

    source = Path(__file__).resolve().parent
    folder = destination.resolve()
    folder.mkdir(exist_ok=True, parents=True)
    _app = QApplication([])
    ico = folder / "VeilNote.ico"
    if not icon("logo").pixmap(96, 96).save(str(ico), "ICO"):
        raise RuntimeError("未能生成程序图标")
    with TemporaryDirectory(prefix="veilnote-", dir=folder) as staging:
        data_args = []
        expected = set()
        if art is not None:
            expected = stage_art(art, Path(staging))
            data_args = ["--add-data", f"{staging}{os.pathsep}veilnote/art"]
        command = [
            sys.executable,
            "-m",
            "PyInstaller",
            "--windowed",
            "--onedir",
            "--log-level",
            "WARN",
            "--name",
            "VeilNote",
            "--specpath",
            str(folder),
            "--distpath",
            str(folder / "release"),
            "--workpath",
            str(folder / "cache"),
            "--icon",
            str(ico),
            "--exclude-module",
            "openpyxl",
            "--exclude-module",
            "PIL",
            "--exclude-module",
            "PySide6.QtNetwork",
            "--exclude-module",
            "PySide6.QtTest",
            *data_args,
            str(source / "main.py"),
        ]
        subprocess.run(command, check=True, cwd=source)
    output = folder / "release" / "VeilNote"
    assets = output / "_internal" / "veilnote" / "art"
    actual = {path.relative_to(assets) for path in assets.rglob("*") if path.is_file()}
    if actual != expected:
        raise RuntimeError("发布包中的界面素材清单与预期不符")
    shutil.copyfile(source / "LICENSE", output / "LICENSE")
    exe = output / "VeilNote.exe"
    subprocess.run([str(exe), "--self-check"], check=True, timeout=75)
    print("已验证程序", exe)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", default=Path("build"), help="构建目录")
    parser.add_argument("--art", type=Path, help="可选的本地插画和动画目录，默认不包含任何素材")
    args = parser.parse_args()
    build(args.destination, args.art)
