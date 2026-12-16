"""Add native region identity metadata to the frozen Patchwork runtime V1 base."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"))
from patchwork_runtime_v2 import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.output)
    print("PATCHWORK RUNTIME V2 BASE PASS:", result["artifact"]["sha256"], "metadata only / unchanged complete BIN")


if __name__ == "__main__":
    main()
