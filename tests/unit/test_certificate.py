from helioslate.pvs.certificate import format_fingerprint


def test_fingerprint_is_colon_separated_sha256() -> None:
    fingerprint = format_fingerprint(b"helioslate")
    assert len(fingerprint.split(":")) == 32
    assert fingerprint == fingerprint.upper()

