"""Public form validation errors name the field they concern (WCAG 3.3.1)."""
from __future__ import annotations

import unittest

try:
    from api.app.field_errors import field_error
except ImportError:  # FastAPI is only present in the API image
    field_error = None


@unittest.skipIf(field_error is None, "FastAPI is not installed")
class FieldErrorShapeTests(unittest.TestCase):
    def test_names_each_field_and_says_the_message_once(self):
        err = field_error("Give an email or a phone number.", "contact_email", "contact_phone")
        self.assertEqual(err.status_code, 400)
        self.assertEqual([d["loc"] for d in err.detail], [["body", "contact_email"], ["body", "contact_phone"]])
        self.assertEqual([d["msg"] for d in err.detail], ["Give an email or a phone number.", ""])

    def test_accepts_a_path_for_custom_questions(self):
        err = field_error("'Dates' is required", ("responses", "dates"))
        self.assertEqual(err.detail[0]["loc"], ["body", "responses", "dates"])


if __name__ == "__main__":
    unittest.main()
