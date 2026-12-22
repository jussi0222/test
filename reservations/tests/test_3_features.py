"""문제 3 픽업 예약 — 회귀 테스트(고치기 전후 모두 통과해야 한다).

지금 = 2026-12-01(화) 14:00, 본점 08:00~20:00 월요일 휴무, 호두 깜빠뉴 하루 한도 12개.
픽업 날짜는 화~토요일로 잡는다(월 · 일요일의 휴무 판단은 test_3_problem.py가 맡는다).
"""

import re

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."
LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."
DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."
QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."
OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


class PickupTestCase(TestCase):
    def setUp(self):
        self.enterContext(frozen_now(NOW))
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        self.product = make_product("호두 깜빠뉴", make_category("빵", "bread"), slug="walnut-campagne")
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)

    def assert_result(self, result, message, before=0):
        """message가 None이면 예약 완료로 1건 늘고, 아니면 그 안내가 보이며 저장이 늘지 않는다."""
        if message is None:
            self.assertRegex(result["message"], r"^예약 완료: 확인 번호 P\d{5}$")
        else:
            self.assertEqual(result["message"], message)
        saved = before + (message is None)
        self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})


class AcceptTest(PickupTestCase):
    # 기능: 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다 (OK) · F-PICKUP-001 · T-PICKUP-001-FUNC-001
    # 경우: 12-02(수) 11:00, 2개 → 예약 완료, 예약 1건 · 알림 1건
    def test_ok_accept(self):
        for date, time, message in [("2026-12-02", "11:00", None)]:
            with self.subTest(date=date, time=time):
                Reservation.objects.all().delete()  # Given
                result = reserve(self.client, self.store, self.product.slug, 2, date, time)  # When
                self.assert_result(result, message)  # Then


class OpeningHoursTest(PickupTestCase):
    # 기능: 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다 (RP2) · F-PICKUP-002 · T-PICKUP-002-FUNC-001
    # 경우: 19:30 / 19:31 / 08:00 / 07:59 → 예약 완료 / 「픽업 시각은 08:00~19:30 사이여야 합니다.」 / 예약 완료 / 같은 안내
    def test_rp2_opening_hours(self):
        for time, message in [("19:30", None), ("19:31", HOURS), ("08:00", None), ("07:59", HOURS)]:
            with self.subTest(time=time):
                Reservation.objects.all().delete()  # Given
                result = reserve(self.client, self.store, self.product.slug, 2, "2026-12-02", time)  # When
                self.assert_result(result, message)  # Then


class LeadTimeTest(PickupTestCase):
    # 기능: 픽업은 지금부터 2시간 뒤부터 받는다 (RP3) · F-PICKUP-003 · T-PICKUP-003-FUNC-001
    # 경우: 12-01 16:00 / 12-01 15:59 → 예약 완료 / 「픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다.」
    def test_rp3_lead_time(self):
        for time, message in [("16:00", None), ("15:59", LEAD)]:
            with self.subTest(time=time):
                Reservation.objects.all().delete()  # Given
                result = reserve(self.client, self.store, self.product.slug, 2, "2026-12-01", time)  # When
                self.assert_result(result, message)  # Then


class DateRangeTest(PickupTestCase):
    # 기능: 픽업 날짜는 오늘부터 7일 이내만 받는다 (RP4) · F-PICKUP-004 · T-PICKUP-004-FUNC-001
    # 경우: 12-08(화) / 12-09(수) / 11-30(어제) 11:00 → 예약 완료 / 「픽업은 오늘부터 7일 이내로만 예약할 수 있습니다.」 / 같은 안내
    def test_rp4_date_range(self):
        for date, message in [("2026-12-08", None), ("2026-12-09", DAYS), ("2026-11-30", DAYS)]:
            with self.subTest(date=date):
                Reservation.objects.all().delete()  # Given
                result = reserve(self.client, self.store, self.product.slug, 2, date, "11:00")  # When
                self.assert_result(result, message)  # Then


class QuantityTest(PickupTestCase):
    # 기능: 한 번에 1~10개만 받는다 (RP5) · F-PICKUP-005 · T-PICKUP-005-FUNC-001
    # 경우: 1개 · 10개 / 0개 · 11개 → 예약 완료 / 「한 번에 1~10개까지 예약할 수 있습니다.」
    def test_rp5_quantity(self):
        for quantities, message in [((1, 10), None), ((0, 11), QUANTITY)]:
            with self.subTest(quantities=quantities):
                for quantity in quantities:
                    Reservation.objects.all().delete()  # Given
                    result = reserve(self.client, self.store, self.product.slug, quantity, "2026-12-02", "11:00")  # When
                    self.assert_result(result, message)  # Then


class CapacityTest(PickupTestCase):
    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-001
    # 경우: 12:00에 10개 뒤 12:00에 2개 / 3개 / 12-03에 10개 뒤 12-02에 10개 → 예약 완료 / 「선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개).」 / 예약 완료
    def test_rp6_capacity(self):
        for prior_date, quantity, message in [("2026-12-02", 2, None), ("2026-12-02", 3, OVER), ("2026-12-03", 10, None)]:
            with self.subTest(prior_date=prior_date, quantity=quantity):
                # Given
                Reservation.objects.all().delete()
                reserve(self.client, self.store, self.product.slug, 10, prior_date, "12:00")
                result = reserve(self.client, self.store, self.product.slug, quantity, "2026-12-02", "12:00")  # When
                self.assert_result(result, message, before=1)  # Then


class PriorityTest(PickupTestCase):
    # 기능: 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다 (PRIO) · F-PICKUP-007 · T-PICKUP-007-FUNC-001
    # 경우: 11개 + 12-09 / 12-09 07:00 / 12-01 07:00 → 수량 안내 / 날짜 범위 안내 / 영업시간 안내
    def test_prio_priority(self):
        for quantity, date, time, message in [
            (11, "2026-12-09", "11:00", QUANTITY),
            (2, "2026-12-09", "07:00", DAYS),
            (2, "2026-12-01", "07:00", HOURS),
        ]:
            with self.subTest(date=date, time=time, quantity=quantity):
                Reservation.objects.all().delete()  # Given
                result = reserve(self.client, self.store, self.product.slug, quantity, date, time)  # When
                self.assert_result(result, message)  # Then


class StatusTableTest(PickupTestCase):
    """저장된 예약을 직접 만든다. 화면으로는 한도를 넘는 예약을 만들 수 없어야 하기 때문이다."""

    # 기능: 예약 현황 표에 날짜 · 매장 · 상품별 합계가 보이고, 한도를 넘으면 「한도 초과」로 표시한다 (C3) · F-PICKUP-010 · T-PICKUP-010-FUNC-001
    # 경우: 날짜 · 매장 · 상품이 다른 예약 5건 / 합계 12개 / 13개 → 7개 · 5개 · 6개 · 7개로 네 줄 / 「정상」 / 「한도 초과」
    def test_c3_status_table(self):
        # Given
        gangnam = make_pickup_store("강남점", closed_weekday=6)
        butter = make_product("버터 식빵", self.product.category, slug="butter-bread")
        main_label = "본점 (08:00~20:00, 월요일 휴무)"
        gangnam_label = "강남점 (08:00~20:00, 일요일 휴무)"
        bread = self.product
        for name, bookings, expected in [
            (
                "묶음",
                [
                    (self.store, bread, "02 08:00", 3),
                    (self.store, bread, "02 12:00", 4),
                    (self.store, bread, "03 11:00", 5),
                    (gangnam, bread, "02 11:00", 6),
                    (self.store, butter, "02 11:00", 7),
                ],
                [
                    ("12-02(수)", main_label, "호두 깜빠뉴", "7개", "12개", "정상"),
                    ("12-03(목)", main_label, "호두 깜빠뉴", "5개", "12개", "정상"),
                    ("12-02(수)", gangnam_label, "호두 깜빠뉴", "6개", "20개", "정상"),
                    ("12-02(수)", main_label, "버터 식빵", "7개", "20개", "정상"),
                ],
            ),
            (
                "한도와 같음",
                [(self.store, bread, "02 11:00", 10), (self.store, bread, "02 12:00", 2)],
                [("12-02(수)", main_label, "호두 깜빠뉴", "12개", "12개", "정상")],
            ),
            (
                "한도 넘음",
                [(self.store, bread, "02 11:00", 10), (self.store, bread, "02 12:00", 3)],
                [("12-02(수)", main_label, "호두 깜빠뉴", "13개", "12개", "한도 초과")],
            ),
        ]:
            with self.subTest(name=name):
                # Given
                Reservation.objects.all().delete()
                for store, product, when, quantity in bookings:
                    Reservation.objects.create(
                        store=store, product=product, quantity=quantity, pickup_at=at(f"2026-12-{when}"), created_at=at(NOW)
                    )
                html = self.client.get("/reservations/new/").content.decode("utf-8")  # When
                # Then
                table = re.search(r'id="reservation-status">(.*?)</table>', html, flags=re.S).group(1)
                cells = [
                    re.findall(r'<td[^>]*data-col="\w+"[^>]*>(.*?)</td>', row, flags=re.S)
                    for row in re.findall(r"<tr>(.*?)</tr>", table, flags=re.S)
                ]
                rows = [tuple(re.sub(r"<[^>]+>", "", cell).strip() for cell in row) for row in cells if row]
                self.assertCountEqual(rows, expected)
