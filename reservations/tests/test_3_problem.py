"""문제 3 픽업 예약 — 재현 테스트(고치기 전에는 실패가 정상, 고친 뒤 통과해야 한다).

지금 = 2026-12-01(화) 14:00. 본점은 월요일 휴무, 강남점은 일요일 휴무. 호두 깜빠뉴 본점 하루 한도 12개.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import frozen_now, make_pickup_store, reserve, saved_counts

ACCEPTED = r"^예약 완료: 확인 번호 P\d{5}$"


class ReproductionTestCase(TestCase):
    def setUp(self):
        self.enterContext(frozen_now("2026-12-01 14:00"))
        self.main = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        self.gangnam = make_pickup_store("강남점", opens=8, closes=20, closed_weekday=6)
        self.product = make_product("호두 깜빠뉴", make_category("빵", "bread"), slug="walnut-campagne")
        DailyCapacity.objects.create(store=self.main, product=self.product, daily_limit=12)


class ClosedWeekdayTest(ReproductionTestCase):
    # 기능: 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다 (C1) · F-PICKUP-008 · T-PICKUP-008-REG-001
    # 경우: 본점 12-07(월) / 본점 12-06(일) / 강남점 12-06(일) / 강남점 12-05(토) → 「선택한 날(월요일)은 본점 휴무일입니다.」 / 예약 완료 / 「선택한 날(일요일)은 강남점 휴무일입니다.」 / 예약 완료
    def test_c1_closed_weekday(self):
        for store, date, message, saved in [
            (self.main, "2026-12-07", r"^선택한 날\(월요일\)은 본점 휴무일입니다\.$", 0),
            (self.main, "2026-12-06", ACCEPTED, 1),
            (self.gangnam, "2026-12-06", r"^선택한 날\(일요일\)은 강남점 휴무일입니다\.$", 0),
            (self.gangnam, "2026-12-05", ACCEPTED, 1),
        ]:
            with self.subTest(store=store.name, date=date):
                Reservation.objects.all().delete()  # Given
                result = reserve(self.client, store, self.product.slug, 2, date, "11:00")  # When
                # Then
                self.assertRegex(result["message"], message)
                self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})


class DailyLimitTest(ReproductionTestCase):
    # 기능: 하루 한도는 시각이 달라도 그날 합계로 센다 (C2) · F-PICKUP-009 · T-PICKUP-009-REG-001
    # 경우: 12-02 11:00에 10개 뒤 12:00에 3개 / 2개 → 「선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개).」 / 예약 완료
    def test_c2_daily_limit(self):
        for quantity, message, saved in [
            (3, r"^선택한 날의 예약 가능 수량을 넘었습니다\(남은 수량 2개\)\.$", 1),
            (2, ACCEPTED, 2),
        ]:
            with self.subTest(quantity=quantity):
                # Given
                Reservation.objects.all().delete()
                reserve(self.client, self.main, self.product.slug, 10, "2026-12-02", "11:00")
                result = reserve(self.client, self.main, self.product.slug, quantity, "2026-12-02", "12:00")  # When
                # Then
                self.assertRegex(result["message"], message)
                self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})
