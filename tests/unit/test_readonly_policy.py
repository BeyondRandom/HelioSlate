import pytest

from helioslate.pvs.errors import ReadOnlyPolicyError
from helioslate.pvs.policy import CACHE_LIVE, QueryKind, ReadQuery, validate_private_host


def test_exact_names_are_encoded_as_data() -> None:
    query = ReadQuery.names("/sys/info/sw_rev", "/sys/info/hwrev")
    assert query.kind is QueryKind.NAMES
    assert query.encoded() == "name=/sys/info/sw_rev,/sys/info/hwrev"


def test_match_cache_query_is_read_only() -> None:
    query = ReadQuery.match("livedata", cache_id=CACHE_LIVE)
    assert query.encoded() == "match=livedata&fmt=obj&cache=hs_live"


@pytest.mark.parametrize(
    "factory",
    [
        lambda: ReadQuery.match("set"),
        lambda: ReadQuery.match("livedata&set=/sys/telemetryws/enable"),
        lambda: ReadQuery.names("/sys/telemetryws/enable=1"),
        lambda: ReadQuery.names("/network/firewall/sshd"),
        lambda: ReadQuery.cached("set"),
        lambda: ReadQuery.tag("meter?set=x"),
    ],
)
def test_mutation_and_unapproved_paths_are_impossible(factory: object) -> None:
    with pytest.raises(ReadOnlyPolicyError):
        factory()  # type: ignore[operator]


@pytest.mark.parametrize("host", ["8.8.8.8", "example.com", "192.168.1.1/path"])
def test_non_private_or_non_literal_hosts_are_rejected(host: str) -> None:
    with pytest.raises(ValueError):
        validate_private_host(host)


def test_private_host_is_accepted() -> None:
    assert validate_private_host("192.168.1.100") == "192.168.1.100"
