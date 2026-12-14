"""Generate student and solution notebooks from a single annotated source.

Sources live in ``notebooks_src/*.py`` in "percent" format::

    # %% [markdown]            markdown cell (lines prefixed with "# ")
    # %% [markdown] answer     markdown cell: kept in the solutions, replaced by an
                               empty "your answer" cell in the student version
    # %% [markdown] hint       student-only collapsible hints (see below)
    # %%                       code cell
    # %% solution-only         code cell kept only in the solution notebook

A ``hint`` cell is written as sections introduced by ``@@ title`` lines; each section becomes a collapsed
``<details>`` block, so students open hints one level at a time (approach, functions to use, almost the
solution) and get "elements of an answer" under each question::

    # %% [markdown] hint
    # @@ Hint 1 - approach
    # Think about ...
    # @@ Hint 2 - functions
    # Use `np.mean`.

Inside a code cell, solution blocks are written as::

    ### BEGIN SOLUTION
    x = 10 * np.log10(y)
    ### STUDENT
    x = ...  # TODO
    ### END SOLUTION

The solution notebook keeps the first part, the student notebook the part after
``### STUDENT`` (or a generic placeholder when absent). Solutions therefore cannot
drift away from the student version.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

from .data import project_root

CELL_RE = re.compile(r"^# %%(?P<md> \[markdown\])?(?P<tags>.*)$")
HINT_INTRO = "*Stuck? Open the hints one at a time, and only after trying.*"
ANSWER_PLACEHOLDER = (
    "**Your answer:**\n\n*(double-click this cell to write your answer)*"
)
GENERIC_STUDENT_STUB = "# YOUR CODE HERE\n..."


def parse_source(text: str) -> list[dict]:
    """Split a percent-format source into cell dictionaries."""
    cells: list[dict] = []
    current: dict | None = None
    for line in text.splitlines():
        match = CELL_RE.match(line)
        if match:
            if current is not None:
                cells.append(current)
            tags = match.group("tags").split()
            current = {
                "type": "markdown" if match.group("md") else "code",
                "tags": tags,
                "lines": [],
            }
        elif current is not None:
            current["lines"].append(line)
    if current is not None:
        cells.append(current)
    for cell in cells:
        while cell["lines"] and not cell["lines"][-1].strip():
            cell["lines"].pop()
        while cell["lines"] and not cell["lines"][0].strip():
            cell["lines"].pop(0)
        if cell["type"] == "markdown":
            cell["lines"] = [
                ln[2:] if ln.startswith("# ") else ln.lstrip("#")
                for ln in cell["lines"]
            ]
    return cells


def validate_cells(cells: list[dict], name: str = "") -> None:
    """Every answer cell must come right after its question, never before it."""
    problems = []
    for i, cell in enumerate(cells):
        is_answer = cell["type"] == "markdown" and "answer" in cell["tags"]
        starts_question = (
            cell["type"] == "markdown"
            and cell["lines"]
            and cell["lines"][0].startswith("**Question")
        )
        if is_answer:
            prev = cells[i - 1] if i else None
            if not (
                prev
                and prev["type"] == "markdown"
                and prev["lines"]
                and prev["lines"][0].startswith("**Question")
            ):
                problems.append(
                    f"answer cell {i} is not directly preceded by a **Question cell"
                )
        if starts_question:
            nxt = cells[i + 1] if i + 1 < len(cells) else None
            if not (nxt and nxt["type"] == "markdown" and "answer" in nxt["tags"]):
                problems.append(
                    f"question cell {i} is not directly followed by an answer cell"
                )
    if problems:
        raise ValueError(f"{name}: " + "; ".join(problems))


def split_solution_blocks(lines: list[str], student: bool) -> tuple[list[str], bool]:
    """Resolve BEGIN/STUDENT/END SOLUTION blocks. Returns (lines, had_solution)."""
    out: list[str] = []
    state = "normal"  # normal | solution | student
    had = False
    for line in lines:
        tag = line.strip()
        if tag == "### BEGIN SOLUTION":
            state, had = "solution", True
            continue
        if tag == "### STUDENT" and state == "solution":
            state = "student"
            continue
        if tag == "### END SOLUTION":
            if student and state == "solution":
                out.extend(GENERIC_STUDENT_STUB.splitlines())
            state = "normal"
            continue
        if state == "normal":
            out.append(line)
        elif state == "solution" and not student:
            out.append(line)
        elif state == "student" and student:
            out.append(line)
    if state != "normal":
        raise ValueError("Unterminated ### BEGIN SOLUTION block")
    return out, had


def render_hint(lines: list[str]) -> str:
    """``@@ title`` sections -> collapsed HTML ``<details>`` blocks (rendered by JupyterLab and VS Code)."""
    sections: list[list] = []
    for line in lines:
        if line.startswith("@@ "):
            sections.append([line[3:].strip(), []])
        elif sections:
            sections[-1][1].append(line)
    blocks = [
        f"<details>\n<summary><b>{title}</b></summary>\n\n"
        + "\n".join(body).strip()
        + "\n\n</details>"
        for title, body in sections
    ]
    return "\n\n".join(blocks)


def build_notebook(
    cells: list[dict], student: bool, title: str
) -> nbformat.NotebookNode:
    nb = new_notebook()
    nb.metadata["kernelspec"] = {
        "display_name": "Python 3 (CPAZMaL workshop)",
        "language": "python",
        "name": "cpazmal",
    }
    nb.metadata["title"] = title
    for cell in cells:
        tags = cell["tags"]
        if "solution-only" in tags and student:
            continue
        if "student-only" in tags and not student:
            continue
        if "hint" in tags:
            if student:
                nb.cells.append(new_markdown_cell(render_hint(cell["lines"])))
            continue
        if cell["type"] == "markdown":
            if "answer" in tags and student:
                nb.cells.append(new_markdown_cell(ANSWER_PLACEHOLDER))
                continue
            source = "\n".join(cell["lines"])
            md = new_markdown_cell(source)
            if "answer" in tags:
                md.metadata["tags"] = ["answer"]
            nb.cells.append(md)
        else:
            lines, had = split_solution_blocks(cell["lines"], student)
            code = new_code_cell("\n".join(lines))
            if had:
                code.metadata["tags"] = ["exercise"]
            nb.cells.append(code)
    nbformat.validate(nb)
    return nb


def build_all(src_dir: Path, out_root: Path) -> list[Path]:
    written = []
    (out_root / "student").mkdir(parents=True, exist_ok=True)
    (out_root / "solutions").mkdir(parents=True, exist_ok=True)
    for src in sorted(src_dir.glob("*.py")):
        cells = parse_source(src.read_text(encoding="utf-8"))
        validate_cells(cells, src.name)
        first_md = next((c for c in cells if c["type"] == "markdown"), None)
        title = first_md["lines"][0].lstrip("# ").strip() if first_md else src.stem
        for student, folder in ((True, "student"), (False, "solutions")):
            nb = build_notebook(cells, student=student, title=title)
            target = out_root / folder / f"{src.stem}.ipynb"
            nbformat.write(nb, target)
            written.append(target)
    return written


def solution_only_lines(cells: list[dict]) -> set[str]:
    """Non-trivial code lines that exist only inside solution blocks of the source."""
    shared: set[str] = set()
    solution: set[str] = set()
    for cell in cells:
        if cell["type"] != "code":
            continue
        stu, _ = split_solution_blocks(cell["lines"], student=True)
        sol, _ = split_solution_blocks(cell["lines"], student=False)
        shared |= {ln.strip() for ln in stu}
        solution |= {
            ln.strip()
            for ln in sol
            if len(ln.strip()) >= 20 and not ln.strip().startswith("#")
        }
    return solution - shared


def check_no_leak(source_file: Path, student_nb: Path) -> list[str]:
    """Solution-only lines of ``source_file`` that appear in the shipped student notebook."""
    secret = solution_only_lines(parse_source(source_file.read_text(encoding="utf-8")))
    nb = nbformat.read(student_nb, as_version=4)
    # Hints may reveal ideas on purpose: only the code cells are compared with the secret solution lines.
    visible = {
        ln.strip()
        for c in nb.cells
        if c.cell_type == "code"
        for ln in c.source.splitlines()
    }
    return sorted(secret & visible)


def execute_notebook(path: Path, timeout: int = 900, inplace: bool = True) -> float:
    """Run a notebook headless with nbclient. Returns the wall time in seconds."""
    import os
    import time

    from nbclient import NotebookClient

    # One MIME bundle per figure keeps the stored outputs small.
    os.environ.setdefault("CPAZMAL_PLOTLY_RENDERER", "plotly_mimetype")
    from jupyter_client.kernelspec import KernelSpecManager

    kernel = (
        "cpazmal" if "cpazmal" in KernelSpecManager().find_kernel_specs() else "python3"
    )
    nb = nbformat.read(path, as_version=4)
    client = NotebookClient(
        nb,
        timeout=timeout,
        kernel_name=kernel,
        resources={"metadata": {"path": str(path.parent)}},
    )
    t0 = time.time()
    client.execute()
    elapsed = time.time() - t0
    if inplace:
        nbformat.write(nb, path)
    return elapsed


COMMON_EXCLUDES = {".venv", "__pycache__", ".ipynb_checkpoints", ".git"}
STUDENT_EXCLUDES = {"notebooks_src", "INSTRUCTOR_NOTES.md", "notebooks/solutions"}


def _excluded(rel: Path, extra: set[str]) -> bool:
    posix = rel.as_posix()
    if (
        rel.suffix == ".zip"
        or rel.name == ".env"
        or any(part in COMMON_EXCLUDES for part in rel.parts)
    ):
        return True
    if rel.parts[0] == "data" and rel.name != ".gitkeep":
        return True
    return any(posix == e or posix.startswith(e + "/") for e in extra)


def make_archives(root: Path, out_dir: Path) -> list[Path]:
    """Write ``<name>-student.zip`` (no solutions, no sources) and ``<name>-instructor.zip`` (everything)."""
    import zipfile

    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for label, extra in (("student", STUDENT_EXCLUDES), ("instructor", set())):
        target = out_dir / f"{root.name}-{label}.zip"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(root.rglob("*")):
                if path.is_dir():
                    continue
                rel = path.relative_to(root)
                if _excluded(rel, extra):
                    continue
                info = zipfile.ZipInfo.from_file(
                    path, arcname=f"{root.name}/{rel.as_posix()}"
                )
                info.compress_type = (
                    zipfile.ZIP_DEFLATED
                )  # from_file keeps the Unix mode (setup.sh stays executable)
                zf.writestr(info, path.read_bytes())
        written.append(target)
    return written


STUDENT_FILES = [
    ".dockerignore",
    ".env.example",
    ".gitattributes",
    ".gitignore",
    ".python-version",
    "Dockerfile",
    "docker-compose.yml",
    "pyproject.toml",
    "uv.lock",
    "setup.sh",
    "setup.ps1",
    "setup.bat",
    "data/.gitkeep",
    "docker/entrypoint.sh",
    ".devcontainer/devcontainer.json",
]


def export_student(
    root: Path, dest: Path, repo_url: str, with_paper: bool = False
) -> list[Path]:
    """Write the self-contained student repository (no solutions, no notebook sources, no instructor notes).

    The student notebooks are placed flat in ``notebooks/``; the README and the advanced guide come from
    ``export/``. Run it after ``cpazmal-build-notebooks`` so that the student notebooks are up to date.
    """
    import shutil

    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(
            f"{dest} is not empty; remove it or choose another folder"
        )
    written: list[Path] = []

    def copy(src: Path, rel: str) -> None:
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        written.append(target)

    for rel in STUDENT_FILES:
        copy(root / rel, rel)
    for py in sorted((root / "src" / "cpazmal_workshop").glob("*.py")):
        copy(py, f"src/cpazmal_workshop/{py.name}")
    notebooks = sorted((root / "notebooks" / "student").glob("*.ipynb"))
    if len(notebooks) < 2:
        raise FileNotFoundError(
            "student notebooks missing: run cpazmal-build-notebooks first"
        )
    for nb in notebooks:
        copy(nb, f"notebooks/{nb.name}")

    folder = repo_url.rstrip("/").removesuffix(".git").rsplit("/", 1)[-1]
    for template, rel in (
        ("README_student.md", "README.md"),
        ("ADVANCED_student.md", "docs/ADVANCED.md"),
    ):
        text = (root / "export" / template).read_text(encoding="utf-8")
        text = text.replace("<REPO_URL>", repo_url).replace("<REPO_FOLDER>", folder)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
        written.append(target)
    if with_paper:
        copy(root / "docs" / "CPAZMAL_GRSL_final.pdf", "docs/CPAZMAL_GRSL_final.pdf")
    # Safety net: nothing that belongs to the instructor may end up in the student repository
    forbidden = [
        p
        for p in dest.rglob("*")
        if p.is_file()
        and (
            "solutions" in p.parts
            or "notebooks_src" in p.parts
            or p.name == "INSTRUCTOR_NOTES.md"
            or p.suffix == ".hdf5"
        )
    ]
    if forbidden:
        raise RuntimeError(f"instructor files in the student export: {forbidden}")
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--src", type=Path, default=project_root() / "notebooks_src")
    parser.add_argument("--out", type=Path, default=project_root() / "notebooks")
    parser.add_argument(
        "--execute",
        action="store_true",
        help="also execute the solution notebooks and keep their outputs",
    )
    parser.add_argument(
        "--package",
        action="store_true",
        help="after building, write the student and instructor zip archives next to the project folder",
    )
    parser.add_argument(
        "--package-only",
        action="store_true",
        help="only write the zip archives from the notebooks as they are now (keeps stored outputs)",
    )
    parser.add_argument(
        "--package-dir",
        type=Path,
        default=None,
        help="where to write the archives (default: the folder containing the project; use dist inside Docker)",
    )
    parser.add_argument(
        "--export-student",
        type=Path,
        default=None,
        metavar="DIR",
        help="write the self-contained student repository into DIR (empty or new); does not rebuild the notebooks",
    )
    parser.add_argument(
        "--repo-url",
        default="https://github.com/<your-org>/<your-repo>.git",
        help="clone URL written in the student README",
    )
    parser.add_argument(
        "--with-paper",
        action="store_true",
        help="also copy docs/CPAZMAL_GRSL_final.pdf into the student repository",
    )
    args = parser.parse_args(argv)
    if args.export_student:
        files = export_student(
            project_root(), args.export_student, args.repo_url, args.with_paper
        )
        print(
            f"student repository written to {args.export_student} ({len(files)} files)"
        )
        if "<" in args.repo_url or "your-org" in args.repo_url:
            print(
                "WARNING: the student README contains a placeholder clone URL; "
                "export again with --repo-url https://github.com/ORG/REPO.git"
            )
        return 0
    archive_dir = args.package_dir or project_root().parent
    if args.package_only:
        for archive in make_archives(project_root(), archive_dir):
            print("archive", archive, f"({archive.stat().st_size / 1e6:.1f} MB)")
        return 0
    written = build_all(args.src, args.out)
    for path in written:
        print("wrote", path)
    if args.execute:
        for path in written:
            if path.parent.name == "solutions":
                print(f"executing {path.name} ...", flush=True)
                print(f"  done in {execute_notebook(path):.0f} s")
    if args.package:
        for archive in make_archives(project_root(), archive_dir):
            print("archive", archive, f"({archive.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
