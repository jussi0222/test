"""문제 2 회원가 — 재현 테스트: 고치기 전에는 실패가 정상, 고친 뒤 통과해야 한다 (harness/CONTRACT-2.md 「재현 테스트」).

맞다고 볼 금액은 업무 규칙(docs/rules-2.md)으로 계산한 값이다. G1 · G2는 측정과 같은 잣대를 쓴다.
"""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import follow_report, source_report

SLUG = "walnut-campagne"


class CartPriceTest(TestCase):
    # 기능: 장바구니 단가도 상세 화면의 회원가와 같다 (C1) · F-PRICING-005 · T-PRICING-005-REG-001
    # 경우: 골드, 호두 깜빠뉴(정가 4,350원) 2개 → 장바구니 단가 = 상세 회원가 「3,910원」, 장바구니 합계 = 주문 금액 「7,820원」
    def test_c1_cart_price_equals_detail_price(self):
        make_product("호두 깜빠뉴", make_category("하드빵", "hard-bread"), price=4350, slug=SLUG)  # Given
        seen = screen_prices(self.client, SLUG, tier="gold")  # When
        # Then
        self.assertEqual(
            {key: seen[key] for key in ["detail", "cart_unit", "cart_total", "order_total"]},
            {"detail": "3,910원", "cart_unit": "3,910원", "cart_total": "7,820원", "order_total": "7,820원"},
        )


class RateSettingTest(TestCase):
    # 기능: 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다 (G1) · F-PRICING-006 · T-PRICING-006-REG-001
    # 경우: 할인율을 15%로 덮어쓰고 골드, 호두 깜빠뉴 2개 → 목록 · 상세 · 장바구니 · 주문 「3,690원」, 배너 「골드 회원 15% 할인」(5/5)
    @override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15})
    def test_g1_all_screens_follow_rate_setting(self):
        make_product("호두 깜빠뉴", make_category("하드빵", "hard-bread"), price=4350, slug=SLUG)  # Given
        report = follow_report(screen_prices(self.client, SLUG, tier="gold"))  # When
        # Then
        behind = {name: value for name, (follows, value) in report.items() if not follows}
        self.assertEqual(behind, {}, f"설정 반영 화면 {len(report) - len(behind)}/{len(report)}")


class RateSourceTest(TestCase):
    # 기능: 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다 (G2) · F-PRICING-007 · T-PRICING-007-REG-001
    # 경우: 앱 코드(catalog의 py, templates의 html) 검색 → 설정 참조 1곳, 하드코딩 0곳
    def test_g2_rate_is_read_once_and_never_hardcoded(self):
        found = source_report()  # Given · When: 지금의 앱 코드를 검색한다
        # Then
        self.assertEqual(
            (len(found["setting_reads"]), found["literals"]),
            (1, []),
            f"설정 참조 {len(found['setting_reads'])}곳 {found['setting_reads']}, 하드코딩 {len(found['literals'])}곳",
        )
