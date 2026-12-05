from datetime import date, timedelta

from pricing_workbench.read_only import PAGE_SIZE, _validity_bucket


def test_m3_validity_bucket_boundaries():
    assert _validity_bucket(-1) == "Expired"
    assert _validity_bucket(0) == "Expiring 30d"
    assert _validity_bucket(30) == "Expiring 30d"
    assert _validity_bucket(31) == "Expiring 60d"
    assert _validity_bucket(60) == "Expiring 60d"
    assert _validity_bucket(61) == "Expiring 90d"
    assert _validity_bucket(90) == "Expiring 90d"
    assert _validity_bucket(91) == "Active"\n    assert _validity_bucket(20, date.today() + timedelta(days=5)) == "Future"\n    assert _validity_bucket(20, date.today(), True) == "Renewed"


def test_m3_agreement_explorer_uses_bounded_page_size():
    assert PAGE_SIZE == 50
