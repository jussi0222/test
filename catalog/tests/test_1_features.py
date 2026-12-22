"""문제 1 상품 목록 — 회귀 테스트: 고치기 전후 모두 통과해야 한다 (harness/CONTRACT-1.md 「지킬 기능」).

맞다고 볼 값은 업무 규칙(docs/rules-1.md, 회원가는 docs/rules-2.md)으로 계산한 값이다.
"""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows

EMPTY_NOTICE = "판매 중인 상품이 없습니다."


class ListTestCase(TestCase):
    def open_list(self, query=""):
        response = self.client.get(f"/products/{query}")
        self.assertEqual(response.status_code, 200)
        return response.content.decode("utf-8")

    def rows(self, query=""):
        return by_name(read_rows(self.open_list(query)))

    def detail_rating(self, slug):
        """상품 상세의 리뷰 제목에 보이는 별점 글자."""
        response = self.client.get(f"/products/{slug}/")
        self.assertEqual(response.status_code, 200)
        found = re.search(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", response.content.decode("utf-8"), re.S)
        self.assertIsNotNone(found, "상세 화면에 리뷰 제목의 별점이 없다")
        return " ".join(found.group(1).split())


class VisibleAndOrderTest(ListTestCase):
    # 판매 중인 상품만 목록에 보인다
    def test_r1_only_active_products_are_listed(self):
        cake = make_category("케이크", "cake")
        for i in range(1, 6):
            make_product(f"판매 상품 {i}", cake)
        make_product("중지 상품", cake, is_active=False)

        for query in ["", "?category=cake"]:
            with self.subTest(query=query):
                self.assertEqual(
                    names(read_rows(self.open_list(query))),
                    [f"판매 상품 {i}" for i in range(1, 6)],
                )

    # 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다
    def test_r2_category_order_then_name(self):
        bread = make_category("식빵", "bread", display_order=2)
        cake = make_category("케이크", "cake", display_order=1)
        make_product("우유 식빵", bread)
        make_product("호두 롤", cake)
        make_product("가루 식빵", bread)
        make_product("녹차 롤", cake)

        self.assertEqual(names(read_rows(self.open_list())), ["녹차 롤", "호두 롤", "가루 식빵", "우유 식빵"])


class IngredientsTest(ListTestCase):
    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_three_are_all_shown_and_fourth_is_counted(self):
        cake = make_category("케이크", "cake")
        make_product("셋", cake, ingredients=["호두", "버터", "달걀"])
        make_product("넷", cake, ingredients=["호두", "설탕", "버터", "달걀"])

        rows = self.rows()
        self.assertEqual(rows["셋"]["ingredients"], "달걀, 버터, 호두")
        self.assertEqual(rows["넷"]["ingredients"], "달걀, 버터, 설탕 외 1개")

    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_names_are_sorted_not_in_insert_order(self):
        cake = make_category("케이크", "cake")
        make_product("다섯", cake, ingredients=["호두", "버터", "밀가루", "설탕", "달걀"])

        self.assertEqual(self.rows()["다섯"]["ingredients"], "달걀, 밀가루, 버터 외 2개")


class StockTest(ListTestCase):
    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_zero_is_soldout_and_one_is_counted(self):
        cake = make_category("케이크", "cake")
        store = make_store("본점")
        make_product("영업 0", cake, stocks=[(store, 0)])
        make_product("영업 1", cake, stocks=[(store, 1)])
        make_product("재고 행 없음", cake)

        rows = self.rows()
        self.assertEqual(rows["영업 0"]["stock"], "품절")
        self.assertEqual(rows["영업 1"]["stock"], "1개")
        self.assertEqual(rows["재고 행 없음"]["stock"], "품절")

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_only_open_stores_are_summed(self):
        cake = make_category("케이크", "cake")
        main, gangnam = make_store("본점"), make_store("강남점")
        closed = make_store("수원점", is_open=False)
        # 리뷰를 함께 둔다: 재고와 리뷰를 한 번에 조인해 더하면 합계가 부풀려진다
        make_product("합산", cake, stocks=[(main, 3), (gangnam, 4), (closed, 10)], reviews=[4, 5, 3])
        make_product("휴업만", cake, stocks=[(closed, 5)])

        rows = self.rows()
        self.assertEqual(rows["합산"]["stock"], "7개")
        self.assertEqual(rows["휴업만"]["stock"], "품절")


def make_rating_products():
    """별점 정답 데이터셋: {상품명: (slug, 규칙으로 계산한 글자)}."""
    cake = make_category("케이크", "cake")
    stores = [make_store("본점"), make_store("강남점")]
    data = [
        ("반올림 올림", "rate-up", [4, 4, 5, 4, (1, True)], "4.3 (4)"),  # 17 / 4 = 4.25
        ("반올림 내림", "rate-down", [4] * 19 + [5] * 6, "4.2 (25)"),  # 106 / 25 = 4.24
        ("리뷰 하나", "rate-one", [5], "5.0 (1)"),
        ("리뷰 없는 상품", "rate-none", [], "리뷰 없음"),
        ("숨김만 있는 상품", "rate-hidden", [(5, True)], "리뷰 없음"),
    ]
    for name, slug, reviews, _ in data:
        # 매장 두 곳의 재고: 재고와 리뷰를 조인해 세면 리뷰 수가 두 배가 된다
        make_product(name, cake, slug=slug, stocks=[(store, 2) for store in stores], reviews=reviews)
    return {name: (slug, expected) for name, slug, _, expected in data}


class RatingTest(ListTestCase):
    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_average_without_hidden_reviews(self):
        expected = make_rating_products()

        rows = self.rows()
        for name, (_, rating) in expected.items():
            with self.subTest(name=name):
                self.assertEqual(rows[name]["rating"], rating)

    # 상품 상세의 별점도 목록과 같게 보인다
    def test_c1_detail_shows_same_rating(self):
        expected = make_rating_products()

        for name, (slug, rating) in expected.items():
            with self.subTest(name=name):
                self.assertEqual(self.detail_rating(slug), rating)


class LinkTest(ListTestCase):
    # 상품명을 누르면 그 상품의 상세 화면으로 간다
    def test_r6_name_links_to_its_detail(self):
        cake = make_category("케이크", "cake")
        make_product("호두 파운드", cake, slug="cake-001")
        make_product("녹차 롤", cake, slug="cake-002")

        rows = self.rows()
        for name, href in [("호두 파운드", "/products/cake-001/"), ("녹차 롤", "/products/cake-002/")]:
            with self.subTest(name=name):
                self.assertEqual(rows[name]["href"], href)
                self.assertContains(self.client.get(href), f'<h1 id="product-name">{name}</h1>', html=True)


class FreshnessTest(ListTestCase):
    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_stock_change_shows_on_next_request(self):
        cake = make_category("케이크", "cake")
        main, gangnam = make_store("본점"), make_store("강남점")
        product = make_product("호두 파운드", cake, stocks=[(main, 3), (gangnam, 4)])
        self.assertEqual(self.rows()["호두 파운드"]["stock"], "7개")

        Stock.objects.filter(product=product, store=main).update(quantity=8)
        self.assertEqual(self.rows()["호두 파운드"]["stock"], "12개")

        Stock.objects.filter(product=product).update(quantity=0)
        self.assertEqual(self.rows()["호두 파운드"]["stock"], "품절")

    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_review_change_shows_on_next_request(self):
        cake = make_category("케이크", "cake")
        product = make_product("호두 파운드", cake, slug="cake-001", reviews=[4])
        self.assertEqual(self.rows()["호두 파운드"]["rating"], "4.0 (1)")
        self.assertEqual(self.detail_rating("cake-001"), "4.0 (1)")

        Review.objects.create(product=product, rating=5)
        self.assertEqual(self.rows()["호두 파운드"]["rating"], "4.5 (2)")
        self.assertEqual(self.detail_rating("cake-001"), "4.5 (2)")

        Review.objects.filter(product=product, rating=4).update(is_hidden=True)
        self.assertEqual(self.rows()["호두 파운드"]["rating"], "5.0 (1)")
        self.assertEqual(self.detail_rating("cake-001"), "5.0 (1)")


class ListScreenTest(ListTestCase):
    # 종류를 고르면 그 종류만 보이고, 없는 종류는 404다
    def test_c2_category_filter_and_unknown_category(self):
        cake = make_category("케이크", "cake", display_order=1)
        bread = make_category("식빵", "bread", display_order=2)
        make_product("녹차 롤", cake)
        make_product("중지 롤", cake, is_active=False)
        make_product("우유 식빵", bread)

        self.assertEqual(names(read_rows(self.open_list("?category=cake"))), ["녹차 롤"])
        self.assertEqual(names(read_rows(self.open_list("?category=bread"))), ["우유 식빵"])
        self.assertEqual(names(read_rows(self.open_list())), ["녹차 롤", "우유 식빵"])
        self.assertEqual(self.client.get("/products/?category=none").status_code, 404)

    # 제목에 보이는 상품 수가 목록의 상품 수와 같다
    def test_c3_heading_counts_listed_products(self):
        self.assertIn('id="row-count">0개</span>', self.open_list())

        cake = make_category("케이크", "cake")
        make_product("하나", cake)
        make_product("둘", cake)
        make_product("중지", cake, is_active=False)
        self.assertIn('id="row-count">2개</span>', self.open_list())

    # 판매 중인 상품이 없으면 안내 문구가 보인다
    def test_c4_empty_notice_only_when_nothing_is_sold(self):
        cake = make_category("케이크", "cake")
        make_product("중지", cake, is_active=False)
        self.assertIn(EMPTY_NOTICE, self.open_list())

        make_product("하나", cake)
        self.assertNotIn(EMPTY_NOTICE, self.open_list())

    # 종류 칸과 정가 칸이 그 상품의 값으로 보인다
    def test_c5_category_and_price_cells(self):
        cake = make_category("케이크", "cake", display_order=1)
        bread = make_category("식빵", "bread", display_order=2)
        make_product("작은 컵케이크", cake, price=999)
        make_product("우유 식빵", bread, price=1000)
        make_product("호두 파운드", cake, price=4350)

        rows = self.rows()
        for name, category, price in [
            ("작은 컵케이크", "케이크", "999원"),
            ("우유 식빵", "식빵", "1,000원"),
            ("호두 파운드", "케이크", "4,350원"),
        ]:
            with self.subTest(name=name):
                self.assertEqual((rows[name]["category"], rows[name]["price"]), (category, price))

    # 골드 회원에게만 회원가 칸이 보인다(10원 미만 버림)
    def test_c6_member_price_column_only_for_gold(self):
        cake = make_category("케이크", "cake")
        make_product("호두 깜빠뉴", cake, price=4350)
        make_product("녹차 롤", cake, price=2990)
        self.assertNotIn("member_price", self.rows()["호두 깜빠뉴"])

        self.client.post("/member/tier/", {"tier": "gold"})
        rows = self.rows()
        self.assertEqual(rows["호두 깜빠뉴"]["member_price"], "3,910원")  # 3,915에서 10원 미만 버림
        self.assertEqual(rows["녹차 롤"]["member_price"], "2,690원")  # 2,691에서 10원 미만 버림
