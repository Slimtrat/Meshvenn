"""Drawn cross-sections -> strict volume -> MeshVenn native surface API.

This authoring adapter lives outside the engine. No Blender/primitive fallback.
"""

import hashlib
import json
import math
from pathlib import Path
import sys


def interpolate(sections, t):
    for first, last in zip(sections, sections[1:]):
        if first[0] <= t <= last[0]:
            u = (t - first[0]) / (last[0] - first[0])
            u = u * u * (3 - 2 * u)
            return [a + (b - a) * u for a, b in zip(first[1:], last[1:])]
    return list(sections[0 if t < sections[0][0] else -1][1:])


class EngineShapes:
    def __init__(self, library, python, package_root, resolution=32):
        sys.path.insert(0, str(Path(package_root) / "lib"))
        from meshvenn_engine import MeshvennEngine
        from meshvenn_engine.core.geometry_diagnostics import VolumeArtifact

        if type(resolution) is not int or not 8 <= resolution <= 64:
            raise ValueError("Bounded native resolution required")
        self.engine = MeshvennEngine(native_library=library, python_executable=python)
        self.VolumeArtifact = VolumeArtifact
        self.resolution = resolution
        self.calls = []

    def loft(self, label, sections):
        if not isinstance(label, str) or not label or "\\" in label or ".." in label:
            raise ValueError("Invalid profile label")
        if not 2 <= len(sections) <= 32 or any(
            len(row) != 5
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in row)
            for row in sections
        ):
            raise ValueError("Finite bounded profile samples required")
        if (
            sections[0][0] != 0
            or sections[-1][0] != 1
            or any(a[0] >= b[0] for a, b in zip(sections, sections[1:]))
        ):
            raise ValueError("Profile stations must increase from zero to one")
        if any(
            rx <= 0 or ry <= 0 or abs(cx) + rx >= 0.47 or abs(cy) + ry >= 0.47
            for _, rx, ry, cx, cy in sections
        ):
            raise ValueError("Profile must remain inside the padded volume")
        n = self.resolution
        raw = bytearray(n**3)
        occupied = []
        for z in range(n):
            t = ((z + 0.5) / n - 0.08) / 0.84
            if not 0 < t < 1:
                continue
            rx, ry, cx, cy = interpolate(sections, t)
            for y in range(n):
                b = ((y + 0.5) / n - 0.5 - cy) / ry
                if abs(b) >= 1:
                    continue
                for x in range(n):
                    a = ((x + 0.5) / n - 0.5 - cx) / rx
                    if a * a + b * b <= 1:
                        raw[(z * n + y) * n + x] = 1
                        occupied.append((x, y, z))
        if not occupied:
            raise ValueError("Empty drawn volume")
        bounds = tuple(
            v
            for axis in range(3)
            for v in (min(p[axis] for p in occupied), max(p[axis] for p in occupied))
        )
        cls = self.VolumeArtifact
        volume = cls(
            n, n, n, bytes(raw).hex(), len(occupied), bounds, cls.digest(n, raw)
        )
        result = self.engine.execute(
            "geometry.mesh",
            dict(
                volume=volume.to_dict(),
                voxel_size=1 / n,
                center_xy=False,
                mesh_mode="surface-nets",
                max_seconds=30,
            ),
        )
        mesh = result["mesh"]
        flat = mesh["vertices"]
        vertices = [list(flat[i : i + 3]) for i in range(0, len(flat), 3)]
        faces = [
            tuple(mesh["indices"][a : a + s])
            for a, s in zip(mesh["polygon_starts"], mesh["polygon_sizes"])
        ]
        # Six bounded Taubin pairs soften raster stair-stepping; engine owns topology.
        neighbors = [set() for _ in vertices]
        for face in faces:
            for a, b in zip(face, face[1:] + face[:1]):
                neighbors[a].add(b)
                neighbors[b].add(a)
        original = [v[:] for v in vertices]
        for factor in (0.45, -0.47) * 6:
            updated = []
            for i, v in enumerate(vertices):
                ns = neighbors[i]
                mean = [sum(vertices[j][k] for j in ns) / len(ns) for k in range(3)]
                updated.append([v[k] + factor * (mean[k] - v[k]) for k in range(3)])
            vertices = updated
        # Fit the reconstructed shell back to the authored section contours.
        # Cap interiors remain native; a smooth station fade preserves closed tips.
        fitted = []
        for x, y, z in vertices:
            station = max(0.0, min(1.0, (z - 0.08) / 0.84))
            rx, ry, cx, cy = interpolate(sections, station)
            dx, dy = (x - 0.5 - cx) / rx, (y - 0.5 - cy) / ry
            rho = math.hypot(dx, dy)
            axial = min(1.0, station / 0.10, (1 - station) / 0.10)
            radial = max(0.0, min(1.0, (rho - 0.45) / 0.35))
            strength = axial * axial * (3 - 2 * axial) * radial
            if rho > 1e-8:
                tx = 0.5 + cx + rx * dx / rho
                ty = 0.5 + cy + ry * dy / rho
                x += (tx - x) * strength
                y += (ty - y) * strength
            fitted.append([x, y, z])
        vertices = fitted
        movement = max(math.dist(a, b) for a, b in zip(original, vertices))
        if movement > 1.5 / n:
            raise ValueError("Host polish exceeds its frozen voxel budget")
        self.calls.append(
            dict(
                label=label,
                sections=sections,
                resolution=n,
                action="geometry.mesh",
                finishing="bounded-taubin-and-authored-contour-fit-v1",
                provenance=result["provenance"],
                mesh_sha256=hashlib.sha256(
                    json.dumps(mesh, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
                polish_max_movement_normalized=movement,
            )
        )
        return [(x - 0.5, y - 0.5, (z - 0.08) / 0.84) for x, y, z in vertices], faces
