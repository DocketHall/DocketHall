"""Some faults pass every automatic check, so the results must never read as a pass.

The screens list these five for a person to judge (web/src/core/PersonChecks.tsx).
"""

import base64
import io

import pytest
from PIL import Image

from app.pdf.check import NEEDS_REVIEW, check_pdf_compliance
from app.pdf.ua import render_pdf_ua


def _picture(description: str) -> str:
    out = io.BytesIO()
    Image.new("RGB", (60, 30), "navy").save(out, format="PNG")
    data = base64.b64encode(out.getvalue()).decode("ascii")
    return f'<img src="data:image/png;base64,{data}" alt="{description}">'


FAULTS = {
    "wrong reading order": (
        "<h1>How to appeal</h1>"
        '<div style="display:flex;flex-direction:column-reverse">'
        "<p>Second, pay the fee.</p><p>First, fill in the form.</p></div>"
    ),
    "false heading": "<h1>Water rates</h1><h2>Please pay by the fifth of the month or a late fee is added.</h2>",
    "poor picture description": "<h1>Road work</h1><p>Where the road is closed:</p>" + _picture("A picture of something"),
    "unclear link": '<h1>Budget</h1><p><a href="https://example.org/budget.pdf">Click here</a></p>',
    "low contrast": '<h1>Parking</h1><p style="color:#cccccc">No parking from 2 to 6 in the morning.</p>',
}


@pytest.mark.parametrize("fault", FAULTS)
def test_a_fault_only_a_person_can_find_is_left_for_a_person(fault):
    report = check_pdf_compliance(render_pdf_ua("Notice to residents", FAULTS[fault]))
    assert [c for c in report["checks"] if c["status"] != "pass"] == []
    assert report["summary"] == NEEDS_REVIEW
    assert report["needs_human_review"]
