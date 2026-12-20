"""The application form takes an optional Raye Community username."""
import pytest

from raye_site import applications as ap

BASE = {"consent": "1", "verify_consent": "1", "role": "beta", "lang": "en", "email": "a@example.org", "why": "I want to test Raye before everyone else does.", "skills": "I test every Linux release on my own laptop and report the bugs I find."}


def test_community_username_is_kept_and_optional():
    assert ap.validate(dict(BASE, community="@raye_fan.1"))["community"] == "raye_fan.1"
    assert ap.validate(dict(BASE))["community"] is None


def test_a_bad_community_username_is_refused():
    with pytest.raises(ValueError, match="community"):
        ap.validate(dict(BASE, community="no spaces <b>"))
