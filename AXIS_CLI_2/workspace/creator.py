"""Creates files and folders inside a project, following the naming template.

Never overwrites: if a name is taken it becomes name-2, name-3, ...
Every creation is written to the project's activity log automatically.
"""
import re
from pathlib import Path

from workspace import config, naming, templates
from workspace.config import WorkspaceError

CODE_EXTS = {"py", "ino", "js", "ts", "tsx", "jsx", "html", "css", "cpp", "c", "h", "hpp",
             "sh", "rs", "go", "java"}
DOC_EXTS = {"md", "txt", "pdf", "docx"}
OTHER_EXTS = {"obj", "stl", "step", "gcode", "3mf", "svg", "json", "csv", "yaml", "yml",
              "toml", "ini", "cfg"}
KNOWN_EXTS = CODE_EXTS | DOC_EXTS | OTHER_EXTS


def _subfolder(ext):
    if ext in CODE_EXTS:
        return "src"
    if ext in DOC_EXTS:
        return "docs"
    return ""


def _unique(directory, base, suffix):
    """First free name: base+suffix, base-2+suffix, ..."""
    candidate, n = base, 2
    while (directory / f"{candidate}{suffix}").exists():
        candidate = f"{base}-{n}"
        n += 1
    return candidate


def create_file(reg, project, ext, label=None):
    ext = ext.lower().lstrip(".")
    if not re.fullmatch(r"[a-z0-9]{1,6}", ext):
        raise WorkspaceError(f"'{ext}' isn't a usable file type")
    slug = naming.slugify(label) if label else ""
    base = project.base + (f"-{slug}" if slug else "")
    root = reg.root / project.folder
    components = reg.components(project)
    title_label = slug or None

    try:
        if ext == "ino":
            # Arduino requires: folder name == main file name
            sketch_dir_parent = root / "src"
            name = _unique(sketch_dir_parent, base, "")
            target_dir = sketch_dir_parent / name
            target_dir.mkdir(parents=True)
            path = target_dir / f"{name}.ino"
        else:
            directory = root / _subfolder(ext)
            directory.mkdir(parents=True, exist_ok=True)
            name = _unique(directory, base, f".{ext}")
            path = directory / f"{name}.{ext}"

        if ext == "pdf":
            title = label.strip() if label else project.name
            templates.make_pdf(path, project, title, components, reg.activity(project, 12))
        elif ext == "docx":
            title = label.strip() if label else project.name
            templates.make_docx(path, project, title, components, reg.activity(project, 12))
        else:
            with open(path, "x", encoding="utf-8") as f:
                f.write(templates.text_file(ext, project, title_label, components))
    except OSError as exc:
        raise WorkspaceError(f"couldn't create the file ({exc.strerror})")

    reg.log(project, f"Created {path.relative_to(root).as_posix()}")
    if ext in ("pdf", "docx"):
        config.open_path(path)
    return path


def create_folder(reg, project, label):
    parts = [naming.slugify(p) for p in re.split(r"[\\/]+", label.strip()) if p.strip()]
    if not parts or any(not p for p in parts):
        raise WorkspaceError("give the folder a name using letters or numbers")
    if len(parts) > 4:
        raise WorkspaceError("folder paths are limited to 4 levels")
    root = (reg.root / project.folder).resolve()
    path = root.joinpath(*parts).resolve()
    if root != path and root not in path.parents:
        raise WorkspaceError("folders must stay inside the project")
    if path.exists():
        raise WorkspaceError(f"{path.relative_to(reg.root).as_posix()} already exists")
    try:
        path.mkdir(parents=True)
    except OSError as exc:
        raise WorkspaceError(f"couldn't create the folder ({exc.strerror})")
    reg.log(project, f"Created folder {path.relative_to(root).as_posix()}")
    return path
