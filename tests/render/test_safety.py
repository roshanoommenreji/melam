from __future__ import annotations

import pytest
from render_helpers import NEEDS, TITLES, sample_plan

from melam.blueprint.model import Architecture, Node, View
from melam.render.mermaid import arch_mermaid, plan_mermaid
from melam.render.text import RenderError, check_safe


@pytest.mark.parametrize("bad", ["https://x.example/a", "me@example.com", "<site>.atlassian.net"])
def test_url_or_email_in_label_raises(bad: str) -> None:
    node = Node(id="a", label=bad, kind="actor", definition="d")
    arch = Architecture("t", "ARCH-1.0", {"system": View((node,), ()), "platform": View()}, (), ())
    with pytest.raises(RenderError):
        arch_mermaid(arch, "system")
    with pytest.raises(RenderError):
        plan_mermaid(sample_plan(), {**TITLES, "WP-01": bad}, NEEDS)


def test_the_site_url_placeholder_is_fine() -> None:
    check_safe("set $JIRA_SITE_URL in .env")
