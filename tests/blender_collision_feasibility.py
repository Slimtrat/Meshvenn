"""Adversarial proof replay on the real GLB, not synthetic source declarations."""

from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.collision_source import read_fixture, source_mesh
from scripts.audit_collision_feasibility import reference_cohorts, verify_record
from scripts.qualify_collision_proxies import cases


def main():
    proof = Path(sys.argv[sys.argv.index("--") + 1])
    deps = Path(sys.argv[sys.argv.index("--") + 2])
    sys.path.insert(0, str(deps.resolve(strict=True)))
    report = json.loads(proof.read_text("utf-8"))
    raw = read_fixture(ROOT / "example/v2/modular/StytchDollDistalChains")
    mesh, _, mapping = source_mesh(
        ROOT / "example/v2/modular/StytchDollDistalChains", raw
    )
    ownership = json.loads(
        (
            ROOT / "example/v2/collision/StytchDollDistalChains/face-ownership.json"
        ).read_text("utf-8")
    )
    cohorts = reference_cohorts(raw, mesh, ownership)
    expected = dict(cases())
    record = next(r for r in report["poses"] if r["pose"] == "upper_arm.R-90")
    result = verify_record(raw, cohorts, record, mapping, expected)
    assert (
        result["infeasible_for_frozen_envelopes"]
        and result["union_gap_lower_bound_m"] > 0.016
    )
    name = next(iter(cohorts))
    mutations = [
        lambda r: r["supporting_normals_rest"].pop(name),
        lambda r: r["rest_from_pose"].pop(name),
        lambda r: r.update(glb_vertex_index=True),
        lambda r: r.update(source_vertex_index=-1),
        lambda r: r["native_point"].__setitem__(0, r["native_point"][0] + 1),
        lambda r: r["native_point"].__setitem__(0, float("nan")),
        lambda r: r["rest_from_pose"][name].__setitem__(
            9, r["rest_from_pose"][name][9] + 1
        ),
        lambda r: r["rest_from_pose"][name].__setitem__(0, float("nan")),
        lambda r: r["certificate"].update(union_gap_lower_bound_m=1),
        lambda r: r["certificate"].update(union_gap_lower_bound_m=float("nan")),
        lambda r: r["certificate"].update(infeasible_for_frozen_envelopes=False),
        lambda r: r["certificate"]["body_gap_lower_bounds_m"].pop(name),
        lambda r: r["rotations"].update({"upper_arm.R": ["Z", 0]}),
        lambda r: r["certificate"].update(target_gap_m=1),
    ]
    for i, mutate in enumerate(mutations):
        changed = deepcopy(record)
        mutate(changed)
        try:
            verify_record(raw, cohorts, changed, mapping, expected)
        except ValueError:
            continue
        raise AssertionError(f"Forged witness case {i} was accepted")
    print(
        "Actual-source proof replay PASS; 14 forged witness cases rejected", flush=True
    )


if __name__ == "__main__":
    main()
