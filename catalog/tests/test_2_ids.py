"""매핑(notes/FEATURE_MAP.md)과 catalog 테스트의 ID 검사, 그리고 검사 로직의 자체 테스트."""

from django.test import SimpleTestCase

from catalog.tests import ids

APP = "catalog"


class CatalogIdTest(SimpleTestCase):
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


PATH = "catalog/tests/test_1_features.py"
ENTRY = "T-CATALOG-004-FUNC-001 → `catalog.tests.test_1_features.StockTest.test_r4_sum` (영업 1개 → 「1개」)"
ROW = f"| F-CATALOG-004 | 재고를 더한다 | `catalog/models.py` | {ENTRY} | 문제 1 R4 |"
MAP = f"| 기능 ID | 기능 | 코드 | 테스트 | 번호 |\n|---|---|---|---|---|\n{ROW}\n"
SOURCE = """class StockTest:
    # 기능: 재고를 더한다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-001
    # 경우: 영업 1개 → 「1개」
    def test_r4_sum(self):
        pass
"""


class IdRuleTest(SimpleTestCase):
    """만들어 낸 매핑 · 소스로 검사가 통과시키는 것과 잡는 것을 확인한다(파일을 만들지 않는다)."""

    def all_errors(self, map_text=MAP, source=SOURCE, path=PATH):
        files = {path: source}
        return [
            *ids.format_errors(map_text),
            *ids.duplicate_errors(APP, map_text, files),
            *ids.mismatch_errors(APP, map_text, files),
        ]

    def assert_caught(self, expected, **changed):
        errors = self.all_errors(**changed)
        self.assertTrue(any(expected in error for error in errors), f"「{expected}」를 못 잡았다: {errors}")

    def test_aligned_map_and_comment_pass(self):
        self.assertEqual(self.all_errors(), [])

    def test_shared_smoke_without_number_passes(self):
        map_text = MAP.replace("문제 1 R4", "없음").replace("test_r4_sum", "test_pages_open")
        source = SOURCE.replace("(R4)", "(번호 없음)").replace("test_r4_sum", "test_pages_open")
        self.assertEqual(self.all_errors(map_text=map_text, source=source), [])

    def test_number_without_digits_passes(self):
        map_text = MAP.replace("문제 1 R4", "문제 3 PRIO").replace("test_r4_sum", "test_prio_sum")
        self.assertEqual(ids.format_errors(map_text), [])

    def test_missing_lines_are_caught(self):
        for expected, prefix in [("「# 기능:", "    # 기능:"), ("「# 경우:", "    # 경우:")]:
            with self.subTest(prefix=prefix):
                source = "\n".join(line for line in SOURCE.splitlines() if not line.startswith(prefix))
                self.assert_caught(expected, source=source)

    def test_comment_that_differs_from_map_is_caught(self):
        for expected, old, new in [
            ("주석에 있는데 매핑에 없다", "T-CATALOG-004-FUNC-001", "T-CATALOG-004-FUNC-009"),
            ("기능 ID이(가) 다르다", "F-CATALOG-004", "F-CATALOG-005"),
            ("기능 이름이(가) 다르다", "재고를 더한다", "재고를 뺀다"),
            ("검증 기준 번호이(가) 다르다", "(R4)", "(R5)"),
            ("경우이(가) 다르다", "영업 1개", "영업 2개"),
        ]:
            with self.subTest(expected=expected):
                self.assert_caught(expected, source=SOURCE.replace(old, new))

    def test_wrong_function_name_or_file_is_caught(self):
        renamed = SOURCE.replace("test_r4_sum", "test_r5_sum")
        self.assert_caught(
            "번호 R4로 시작하지 않는다", map_text=MAP.replace("test_r4_sum", "test_r5_sum"), source=renamed
        )
        self.assert_caught("매핑에 적힌 테스트가 없다", source=renamed)
        self.assert_caught(
            "문제 1의 테스트 파일이 아니다",
            map_text=MAP.replace("test_1_features", "test_2_features"),
            path=PATH.replace("test_1_", "test_2_"),
        )

    def test_bad_map_is_caught(self):
        for expected, map_text in [
            ("기능 ID 형식", MAP.replace("| F-CATALOG-004 |", "| F-CAKE-4 |")),
            ("테스트 칸의 꼴", MAP.replace(" (영업 1개 → 「1개」)", "")),
            ("테스트 ID가 기능 ID와 다르다", MAP.replace("| F-CATALOG-004 |", "| F-CATALOG-005 |")),
            ("검증 기준 번호 칸", MAP.replace("문제 1 R4", "R4")),
            ("매핑의 기능 ID가 겹친다", MAP + ROW + "\n"),
            ("표가 없다", ""),
        ]:
            with self.subTest(expected=expected):
                self.assert_caught(expected, map_text=map_text)

    def test_duplicate_comment_id_is_caught(self):
        second = SOURCE.split("\n", 1)[1].replace("test_r4_sum", "test_r4_again")
        self.assert_caught("테스트 주석의 테스트 ID가 겹친다", source=SOURCE + "\n" + second)
