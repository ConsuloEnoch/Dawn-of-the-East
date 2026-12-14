"""用现有地图工具生成独立的版本目录。只给版本号时校验已有版本。"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED


ROOT = Path(__file__).resolve().parent
MOD_ID = "local.dote.main"
META = Path("DOTE/.metadata/metadata.json")


def checksums(folder):
    lines = []
    for path in sorted(folder.rglob("*")):
        if path.is_file() and path != folder / "SHA256SUMS.txt":
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            lines.append(f"{digest}  {path.relative_to(folder).as_posix()}\n")
    return "".join(lines)


def verify(folder):
    version = folder.name
    if (folder / "SHA256SUMS.txt").read_text("utf-8") != checksums(folder):
        raise ValueError("文件内容或清单有变动，请对照 SHA256SUMS.txt。")
    metadata = json.loads((folder / META).read_text("utf-8"))
    if metadata["version"] != version or metadata["id"] != MOD_ID:
        raise ValueError("版本号或模组 ID 与归档不一致。")
    paths = sorted(p for p in (folder / "DOTE").rglob("*") if p.is_file())
    with ZipFile(folder / f"DOTE_{version}.zip") as archive:
        names = [p.relative_to(folder).as_posix() for p in paths]
        if sorted(archive.namelist()) != sorted(names):
            raise ValueError("压缩包目录与 DOTE 文件夹不一致。")
        for name, path in zip(names, paths):
            if archive.read(name) != path.read_bytes():
                raise ValueError(f"压缩包内文件不一致：{name}")
    print(f"{version} 校验通过，ZIP 与 DOTE 目录内的 {len(paths)} 个文件一致。")


def build(destination, source):
    if destination.exists():
        raise FileExistsError(f"已有 {destination.name} 版，请另选版本号。")
    sys.path.insert(0, str(ROOT.parent / "地图工具" / "源码"))
    from export_mod import compile_plan

    version = destination.name
    with TemporaryDirectory(dir=ROOT) as temp:
        stage = Path(temp) / version
        stage.mkdir()
        project = stage / f"DOTE_{version}_工程.json"
        shutil.copyfile(source, project)
        export = compile_plan(project, Path(temp))
        mod, = export.glob("DOTE_*")
        shutil.copytree(mod, stage / "DOTE")
        meta = json.loads((stage / META).read_text("utf-8-sig"))
        meta.update(name=f"日出东方 · Dawn of the East {version}", id=MOD_ID, version=version)
        (stage / META).write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8", newline="\n")
        with ZipFile(stage / f"DOTE_{version}.zip", "x", ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted((stage / "DOTE").rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(stage).as_posix())
        (stage / "SHA256SUMS.txt").write_text(checksums(stage), encoding="utf-8", newline="\n")
        verify(stage)
        stage.rename(destination)
        print((export / "导出核对.txt").read_text("utf-8-sig").split("人工复核")[-1].strip())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("version", help="三段式版本号，例如 0.0.1")
    cli.add_argument("project", type=Path, nargs="?", help="新版本的工坊或地图工程 JSON")
    args = cli.parse_args()
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", args.version):
        cli.error("请使用三段式版本号，例如 0.0.1")
    try:
        if args.project:
            build(ROOT / args.version, args.project)
        else:
            verify(ROOT / args.version)
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
