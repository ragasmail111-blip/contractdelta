"""Create a disposable Git repository with one real baseline and candidate commit.

Run: python examples/git_demo.py path-to-new-demo-directory
Then compare HEAD~1 and HEAD using the generated trusted manifest.
"""
from pathlib import Path
import argparse
import subprocess


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    args = p.parse_args()
    directory = args.directory.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    repo = directory / "repo"
    repo.mkdir()
    def git(*args):
        subprocess.run(["git", "-C", str(repo), *args], check=True,
                       stdout=subprocess.DEVNULL)
    git("init", "-q")
    git("config", "user.name", "ContractDelta demo")
    git("config", "user.email", "demo@example.invalid")
    git("config", "core.autocrlf", "false")
    for name, source in (("reference", "baseline"), ("candidate", "candidate")):
        (repo / "build.py").write_bytes((Path(__file__).parent / "artifacts" / source / "build.py").read_bytes())
        git("add", "build.py")
        git("commit", "-qm", name)
    (directory / "contracts.toml").write_bytes((Path(__file__).parent / "artifacts" / "contracts.toml").read_bytes())
    print(f"Demo created in {directory}")


if __name__ == "__main__":
    main()
