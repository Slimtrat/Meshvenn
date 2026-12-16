"""Whole native-chain replacements; gameplay policy belongs to the consumer."""

PACK_ID = "stytch-body-v1"
CATALOG = (
    ("salvage-arm-l", "Bras-pince", "left-arm", "upper_arm.L", "forearm.L", "hand.L"),
    ("impact-arm-r", "Bras-maillet", "right-arm", "upper_arm.R", "forearm.R", "hand.R"),
    ("trail-leg-l", "Jambe legere", "left-leg", "thigh.L", "shin.L", "foot.L"),
    ("anchor-leg-r", "Jambe stabilisee", "right-leg", "thigh.R", "shin.R", "foot.R"),
)


def definitions():
    return [
        dict(
            id=id,
            label=label,
            category="replacement",
            family="body",
            parent_joint=upper,
            owner_region=region,
            replaces_region=region,
            socket_id=None,
            consumer_mount=None,
            native_chain=[upper, lower, distal],
            compatibility=dict(
                exclusive_region=region,
                normalization="inherit-once",
                physical_contact_qualified=False,
            ),
            design_intent=dict(implemented_gameplay=False),
        )
        for id, label, region, upper, lower, distal in CATALOG
    ]
