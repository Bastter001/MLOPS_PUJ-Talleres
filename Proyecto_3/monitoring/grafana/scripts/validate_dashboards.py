import json

from itertools import combinations
from pathlib import Path


directory = (
    Path(__file__).resolve().parents[3]
    / "gitops"
    / "manifests"
    / "grafana"
    / "dashboards"
)

files = sorted(
    directory.glob("*.json")
)

assert len(files) == 3

uids = set()

total_panels = 0


for path in files:

    data = json.loads(
        path.read_text()
    )

    assert data["uid"] not in uids

    uids.add(
        data["uid"]
    )

    panels = data["panels"]

    identifiers = [
        panel["id"]
        for panel in panels
    ]

    assert len(identifiers) == len(
        set(identifiers)
    )

    for panel in panels:

        position = panel["gridPos"]

        assert position["x"] >= 0
        assert position["y"] >= 0

        assert position["w"] > 0
        assert position["h"] > 0

        assert (
            position["x"] + position["w"]
        ) <= 24

        assert panel["datasource"]["uid"] == (
            "proyecto3-prometheus"
        )

        assert panel["targets"]

        for target in panel["targets"]:

            assert target["expr"].strip()

            assert target["datasource"]["uid"] == (
                "proyecto3-prometheus"
            )

    for a, b in combinations(panels, 2):

        p = a["gridPos"]
        q = b["gridPos"]

        overlap = (
            p["x"] < q["x"] + q["w"]
            and q["x"] < p["x"] + p["w"]
            and p["y"] < q["y"] + q["h"]
            and q["y"] < p["y"] + p["h"]
        )

        assert not overlap, (
            path.name,
            a["title"],
            b["title"]
        )

    total_panels += len(panels)

    print(
        "DASHBOARD_VALIDATED:",
        path.name,
        len(panels)
    )


assert total_panels == 30

print("TOTAL_PANELS:", total_panels)

print("GRAFANA_DASHBOARD_VALIDATION: SUCCESS")
