"""Portable native-coordinate serialization for the opt-in dense authoring recipe."""


def canonical_surface(offset, points):
    # 1e-6 native units = 0.027808um for the pinned source. Quantizing the
    # offset and local point moves a world vertex by at most 0.0482um in rest.
    # This is serialization precision, not an increased fitting tolerance.
    def coordinate(value):
        return round(float(value), 6) or 0.0

    return (
        [coordinate(value) for value in offset],
        [
            list(point)
            for point in sorted({tuple(coordinate(v) for v in p) for p in points})
        ],
    )
