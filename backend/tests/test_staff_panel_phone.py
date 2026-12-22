"""The staff panel on a phone: nothing may be wider than the screen."""
import re
import unittest

from raye_site import staff_panel


class PhoneLayoutTest(unittest.TestCase):
    def rule(self, selector):
        found = re.search(r"(?m)^" + re.escape(selector) + r"\{([^}]*)\}", staff_panel.CSS)
        self.assertIsNotNone(found, selector)
        return found.group(1)

    def test_the_section_tabs_scroll_inside_their_own_row(self):
        self.assertIn("overflow-x:auto", self.rule("#tabs"))
        self.assertIn("flex:none", self.rule("#tabs button"))

    def test_the_columns_may_get_narrower_than_their_text(self):
        self.assertIn("minmax(0,1fr)", self.rule(".cols"))
        self.assertNotRegex(staff_panel.CSS, r"@media\(max-width:760px\)\{\.cols\{grid-template-columns:1fr\}")

    def test_the_header_wraps(self):
        self.assertIn("flex-wrap:wrap", self.rule(".bar"))


if __name__ == "__main__":
    unittest.main()
