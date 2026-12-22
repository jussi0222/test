"""문제 1 상품 목록 — 재현 테스트: 고치기 전에는 실패가 정상이다 (harness/CONTRACT-1.md 「재현 테스트」)."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.tests.factories import make_category, make_products, make_store

QUERY_LIMIT = 8


class ProductListQueryCountTest(TestCase):
    def count_queries(self, expected_rows):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get("/products/")
        self.assertEqual(response.content.count(b"data-product="), expected_rows)
        return len(captured.captured_queries)

    # 기능: 목록을 여는 쿼리 수가 상품 수와 무관하다 (G1) · F-CATALOG-013 · T-CATALOG-013-REG-001
    # 경우: 상품 5개 / 25개로 /products/ 열기 → 쿼리 수가 같고 8개 이하
    def test_g1_query_count_does_not_grow_with_products(self):
        category = make_category("케이크", "cake")
        stores = [make_store(), make_store(), make_store(is_open=False)]
        make_products(5, category, stores)
        few = self.count_queries(5)
        make_products(20, category, stores)
        many = self.count_queries(25)

        message = f"상품 5개 → 쿼리 {few}개, 상품 25개 → 쿼리 {many}개({many - few}개 증가)"
        self.assertEqual(few, many, message)
        self.assertLessEqual(many, QUERY_LIMIT, message)
