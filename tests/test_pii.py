"""PII detector tests — synthetic fake identifiers only (never real PII)."""

from __future__ import annotations

from src.safety.pii import contains_pii, detect_pii


def test_detects_synthetic_pan():
    hits = detect_pii("Please use PAN ABCDE1234F for KYC")
    assert any(h.category == "pan" for h in hits)
    assert contains_pii("PAN ABCDE1234F")


def test_detects_synthetic_aadhaar():
    # Fake 12-digit pattern only — not a real Aadhaar
    hits = detect_pii("Aadhaar 2345 6789 0123 on the form")
    assert any(h.category == "aadhaar" for h in hits)


def test_detects_email():
    hits = detect_pii("Contact me at user.test@example.com please")
    assert any(h.category == "email" for h in hits)


def test_detects_phone():
    hits = detect_pii("Call me on 9876543210 tomorrow")
    assert any(h.category == "phone" for h in hits)


def test_detects_otp_context():
    hits = detect_pii("My OTP is 482913 for login")
    assert any(h.category == "otp" for h in hits)


def test_detects_account_number_label():
    hits = detect_pii("Account number 12345678901234 is mine")
    assert any(h.category == "account" for h in hits)


def test_clean_factual_question_has_no_pii():
    q = "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
    assert detect_pii(q) == []
    assert not contains_pii(q)


def test_detect_pii_does_not_echo_secrets_in_hit():
    """Hits expose category only — no matched substring field."""
    hits = detect_pii("email leak@example.com and PAN ABCDE1234F")
    assert hits
    for hit in hits:
        assert hasattr(hit, "category")
        assert not hasattr(hit, "value")
        assert "ABCDE1234F" not in repr(hit)
        assert "leak@example.com" not in repr(hit)
