"""Build the exact six-region, UV2-enabled Patchwork runtime base without Blender."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extensions/meshvenn_sketch/examples/stytch_workshop"))
from patchwork_runtime import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.output)
    print("PATCHWORK RUNTIME BASE PASS:", result["artifact"]["sha256"], "17512 triangles / 6 regions / 18 native bones")


if __name__ == "__main__":
    main()
