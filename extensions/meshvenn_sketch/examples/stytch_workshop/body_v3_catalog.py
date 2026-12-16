"""Drawn, MeshVenn-authored whole limbs on the exact latest public dummy."""

from body_catalog import definitions as previous_definitions

PACK_ID = "stytch-body-v3"
TARGET_FOLDER = "StytchDummyClothJoints"
TARGET_SHA = "47bcd4a8d9965584d8fca38399a2e680b6277522061c5dce7f11743b991757f0"
SOURCE_SHA = "cfb09d64305b4cb15e817c3c3e9caa8bc12a2c34dbe2bb40f90556acd92d7267"


def definitions():
    result = previous_definitions()
    labels = [
        "Bras pince Bourgeon",
        "Bras maillet Tambour",
        "Jambe Bottine",
        "Jambe Sabot",
    ]
    for spec, label in zip(result, labels):
        spec["id"] += "-v3"
        spec["label"] = label
        spec["style_profile"] = "drawn-workshop-v3"
    return result
