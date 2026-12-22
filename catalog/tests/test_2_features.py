"""문제 2 회원가 — 회귀 테스트: 고치기 전후 모두 통과해야 한다 (harness/CONTRACT-2.md 「지킬 기능」).

맞다고 볼 금액은 업무 규칙(docs/rules-2.md)으로 계산한 값이다.
지금 장바구니가 틀리게 계산하는 정가(4,350원, 골드)의 장바구니 값은 여기서 보지 않는다 — 재현 테스트(C1)가 맡는다.
"""

import re

from django.test import TestCase

from catalog.models import Order, OrderLine
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import read_rows
from catalog.tests.pricing_flow import screen_prices, set_tier

GOLD_BANNER = 'id="member-banner">골드 회원 10% 할인<'


class MemberScreenTestCase(TestCase):
    def open_screens(self):
        """머리글이 있는 화면 6개의 {화면 이름: HTML}. 상품 slug=pound가 있어야 하고, 주문을 하나 만든다."""
        self.client.post("/cart/add/pound/", {"quantity": 1})
        paths = {
            "홈": "/",
            "상품 목록": "/products/",
            "상품 상세": "/products/pound/",
            "장바구니": "/cart/",
            "주문 완료": self.client.post("/order/")["Location"],
            "픽업 예약": "/reservations/new/",
        }
        return {name: self.client.get(path).content.decode("utf-8") for name, path in paths.items()}


class BasicPriceTest(MemberScreenTestCase):
    # 기능: 일반 등급에는 모든 화면에서 정가가 보인다 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001
    # 경우: 정가 4,350원 일반 / 같은 상품 골드 / 정가 999원 일반 → 「4,350원」 / 「3,910원」 / 「999원」
    def test_p1_basic_price(self):
        screens = ["list", "detail", "cart_unit", "order_unit"]
        for price, tier, expected in [
            (4350, "basic", dict.fromkeys(screens, "4,350원") | {"order_total": "8,700원", "banner": ""}),
            (4350, "gold", dict.fromkeys(["list", "detail", "order_unit"], "3,910원")),
            (999, "basic", dict.fromkeys(screens, "999원") | {"order_total": "1,998원", "banner": ""}),
        ]:
            with self.subTest(price=price, tier=tier):
                # Given
                slug = f"p{price}-{tier}"
                make_product(f"상품 {slug}", make_category(slug=slug), price=price, slug=slug)
                # When
                seen = screen_prices(self.client, slug, tier=tier)
                # Then
                self.assertEqual({key: seen[key] for key in expected}, expected)


class GoldPriceTest(MemberScreenTestCase):
    # 기능: 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 (P2) · F-PRICING-002 · T-PRICING-002-FUNC-001
    # 경우: 골드, 정가 4,350원 / 2,990원 / 4,000원 → 「3,910원」 / 「2,690원」 / 「3,600원」
    def test_p2_gold_price(self):
        units = ["list", "detail", "cart_unit", "order_unit"]
        totals = ["cart_line", "cart_total", "order_total"]
        for price, expected in [
            (4350, dict.fromkeys(["list", "detail", "order_unit"], "3,910원") | {"order_total": "7,820원"}),
            (2990, dict.fromkeys(units, "2,690원") | dict.fromkeys(totals, "5,380원")),
            (4000, dict.fromkeys(units, "3,600원") | dict.fromkeys(totals, "7,200원")),
        ]:
            with self.subTest(price=price):
                # Given
                slug = f"p{price}"
                make_product(f"상품 {slug}", make_category(slug=slug), price=price, slug=slug)
                # When
                seen = screen_prices(self.client, slug, tier="gold")
                # Then
                self.assertEqual({key: seen[key] for key in expected}, expected)


class LineTotalTest(MemberScreenTestCase):
    # 기능: 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3) · F-PRICING-003 · T-PRICING-003-FUNC-001
    # 경우: 골드, 정가 4,000원 2개 + 5,000원 1개 → 줄 「7,200원」 · 「4,500원」, 합계 「11,700원」
    def test_p3_line_total(self):
        for items, lines, total in [
            ([("pound", 4000, 2), ("roll", 5000, 1)], {"pound": "7,200원", "roll": "4,500원"}, "11,700원"),
        ]:
            with self.subTest(total=total):
                # Given
                cake = make_category(slug="cake")
                set_tier(self.client, "gold")
                for slug, price, quantity in items:
                    make_product(f"상품 {slug}", cake, price=price, slug=slug)
                    self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
                # When
                cart = self.client.get("/cart/").content.decode("utf-8")
                order = self.client.post("/order/", follow=True).content.decode("utf-8")
                # Then
                for html, total_id in [(cart, "cart-total"), (order, "order-total")]:
                    rows = read_rows(html.replace("<tr data-line=", "<tr data-product="))
                    self.assertEqual({row["slug"]: row["line_total"] for row in rows}, lines)
                    self.assertRegex(html, rf'id="{total_id}"[^>]*>\s*(<[^>]+>)?\s*{total}')


class BannerTest(MemberScreenTestCase):
    # 기능: 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다 (P4) · F-PRICING-004 · T-PRICING-004-FUNC-001
    # 경우: 할인율 10%, 골드 / 일반 → 화면 6개에 「골드 회원 10% 할인」 / 배너 없음
    def test_p4_banner(self):
        make_product("호두 파운드", make_category(slug="cake"), price=4000, slug="pound")  # Given
        for tier, shown in [("gold", True), ("basic", False)]:
            with self.subTest(tier=tier):
                set_tier(self.client, tier)  # Given
                screens = self.open_screens()  # When
                # Then
                for name, html in screens.items():
                    self.assertEqual(GOLD_BANNER in html, shown, name)
                    self.assertEqual('id="member-banner"' in html, shown, name)
                self.assertEqual("3,600원" in screens["상품 상세"], shown)  # 배너의 10%가 실제로 적용된다


class OrderSaveTest(MemberScreenTestCase):
    # 기능: 주문하면 주문이 저장되고 장바구니가 비워진다 (C2) · F-PRICING-009 · T-PRICING-009-FUNC-001
    # 경우: 골드, 정가 4,000원 2개 주문 / 빈 장바구니 주문 → 주문 1건 · 줄 1건, 「7,200원」 / 주문 0건, 둘 다 「장바구니 (0)」
    def test_c2_order_save(self):
        # Given
        make_product("호두 파운드", make_category(slug="cake"), price=4000, slug="pound")
        set_tier(self.client, "gold")
        for quantity, saved, shown in [(2, (1, 1), "7,200원"), (0, (0, 0), 'id="cart-empty"')]:
            with self.subTest(quantity=quantity):
                # Given
                Order.objects.all().delete()
                if quantity:
                    self.client.post("/cart/add/pound/", {"quantity": quantity})
                # When
                page = self.client.post("/order/", follow=True).content.decode("utf-8")
                cart = self.client.get("/cart/").content.decode("utf-8")
                # Then
                self.assertEqual((Order.objects.count(), OrderLine.objects.count()), saved)
                self.assertIn(shown, page)
                self.assertIn("장바구니 (0)", cart)


class DetailContentTest(MemberScreenTestCase):
    # 기능: 상품 상세에 재료 · 영업 매장 재고 · 리뷰가 보인다 (C3) · F-CATALOG-014 · T-CATALOG-014-FUNC-001
    # 경우: 재료 3개, 영업 3개 · 휴업 10개, 리뷰 1개 · 숨김 1개 / 재료 · 리뷰 없음, 휴업에만 5개 → 「재료: 달걀, 버터, 호두」 · 「본점: 3개」 · 「★4」 / 「등록된 재료 없음」 · 「품절」 · 「리뷰 없음」
    def test_c3_detail_content(self):
        # Given
        main, closed = make_store("본점"), make_store("수원점", is_open=False)
        cake = make_category(slug="cake")
        for slug, data, shown, hidden in [
            (
                "full",
                {"ingredients": ["호두", "버터", "달걀"], "stocks": [(main, 3), (closed, 10)], "reviews": [4, (1, True)]},
                ["재료: 달걀, 버터, 호두", "본점: 3개", "★4"],
                ["수원점", "★1"],
            ),
            (
                "empty",
                {"stocks": [(closed, 5)]},
                ["등록된 재료 없음", '<p class="soldout">품절</p>', '<p class="muted">리뷰 없음</p>'],
                ["수원점"],
            ),
        ]:
            with self.subTest(product=slug):
                make_product(f"상품 {slug}", cake, slug=slug, **data)  # Given
                html = self.client.get(f"/products/{slug}/").content.decode("utf-8")  # When
                # Then
                for text in shown:
                    self.assertIn(text, html)
                for text in hidden:
                    self.assertNotIn(text, html)


class TierKeptTest(MemberScreenTestCase):
    # 기능: 머리글에서 고른 회원 등급이 다음 화면에도 유지된다 (C4) · F-COMMON-002 · T-COMMON-002-FUNC-001
    # 경우: 골드 선택 / 골드 뒤 일반 선택 → 화면 6개에 「골드」 / 「일반」이 골라져 있음
    def test_c4_tier_kept(self):
        make_product("호두 파운드", make_category(slug="cake"), price=4000, slug="pound")  # Given
        for choices, kept in [(["gold"], "gold"), (["gold", "basic"], "basic")]:
            with self.subTest(choices=choices):
                # Given
                for tier in choices:
                    set_tier(self.client, tier)
                screens = self.open_screens()  # When
                # Then
                for name, html in screens.items():
                    self.assertEqual(re.findall(r'<option value="(\w+)"\s+selected', html), [kept], name)
