"""Assemble a study checkout without changing the original reference repository."""
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
BASE = "724e473ce368f21626990d7843dd343efaa053b9"
UPSTREAM = "https://github.com/zyc-zzz/-QEMU-virt-AArch64-Linux-Bootloader-.git"


def main():
    target = HERE / "worktree"
    if target.exists():
        raise SystemExit("worktree already exists. Preserve your changes and use a fresh directory.")
    subprocess.run([
        "git", "clone", "--no-checkout", "-c", "core.autocrlf=false",
        "-c", "core.longpaths=true", UPSTREAM, str(target)
    ], check=True)

    def git(*args):
        subprocess.run(["git", "-C", str(target), *args], check=True)

    git("checkout", "--detach", BASE)
    git("diff", "--exit-code", "--quiet", "HEAD")
    git("apply", "--unidiff-zero", "--whitespace=nowarn", str(HERE / "bootloader.patch"))
    for path in (HERE / "additions").rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            dest = target / path.relative_to(HERE / "additions")
            if dest.exists():
                raise FileExistsError(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
    print(f"Ready: {target}")


if __name__ == "__main__":
    main()
