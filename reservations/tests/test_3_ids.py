"""매핑(notes/FEATURE_MAP.md)과 reservations 테스트의 ID 검사."""

from django.test import SimpleTestCase

from catalog.tests import ids

APP = "reservations"


class ReservationIdTest(SimpleTestCase):
    def assert_no_errors(self, errors):
        self.assertFalse(errors, "; ".join(errors))

    # 매핑의 기능 ID · 테스트 ID 형식이 맞다
    def test_ids_format(self):
        self.assert_no_errors(ids.format_errors())

    # 기능 ID · 테스트 ID가 겹치지 않는다
    def test_ids_unique(self):
        self.assert_no_errors(ids.duplicate_errors(APP))

    # 매핑과 테스트가 어긋나지 않는다
    def test_ids_match_tests(self):
        self.assert_no_errors(ids.mismatch_errors(APP))
