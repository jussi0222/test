"""매핑(notes/FEATURE_MAP.md)과 테스트가 어긋나지 않는지 검사하는 공통 로직. ID 형식은 CLAUDE.md 「ID 규칙」.

test_2_ids.py(catalog)와 test_3_ids.py(reservations)가 함께 쓴다. 검사 함수는 매핑 글과 {파일 경로: 소스}를
인자로 받을 수 있다(자체 테스트용). 주지 않으면 저장소의 것을 읽는다.
"""

import ast
import re
from collections import Counter
from pathlib import PurePosixPath

from django.conf import settings

MAP_PATH = "notes/FEATURE_MAP.md"
NO_NUMBER = "번호 없음"
DOMAINS = "CATALOG|PRICING|PICKUP|COMMON"
TYPES = "FUNC|REG|INT|PERF"
FEATURE_ID = re.compile(rf"F-(?P<domain>{DOMAINS})-(?P<number>\d{{3}})")
TEST_ID = re.compile(rf"T-(?P<domain>{DOMAINS})-(?P<number>\d{{3}})-(?:{TYPES})-\d{{3}}")
TEST_ENTRY = re.compile(r"(?P<id>\S+) → `(?P<label>[\w.]+)` \((?P<case>.+ → .+)\)")
CONTRACT_CELL = re.compile(r"문제 (?P<problem>\d) (?P<number>[A-Z]+\d*)|없음")
FEATURE_LINE = re.compile(r"# 기능: (?P<name>.+) \((?P<number>[^()]+)\) · (?P<feature>F-\S+) · (?P<test>T-\S+)")
CASE_LINE = re.compile(r"# 경우: (?P<case>.+ → .+)")


def read_map_text():
    return (settings.BASE_DIR / MAP_PATH).read_text(encoding="utf-8")


def read_test_files(app):
    """{"catalog/tests/test_1_features.py": 소스} — ID 검사 파일(*_ids.py)은 뺀다."""
    return {
        f"{app}/tests/{path.name}": path.read_text(encoding="utf-8")
        for path in sorted((settings.BASE_DIR / app / "tests").glob("test_*.py"))
        if not path.stem.endswith("_ids")
    }


def parse_map(text):
    """([행 dict], [표를 읽다가 찾은 문제])."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("| 기능 ID |")), None)
    if start is None:
        return [], [f"{MAP_PATH}: 「기능 ID」로 시작하는 표가 없다"]

    rows, errors = [], []
    for line in lines[start + 2:]:
        if not line.startswith("|"):
            break
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 5:
            errors.append(f"{MAP_PATH}: 칸이 5개가 아니다 — {line[:60]}")
            continue
        rows.append(dict(zip(("feature", "name", "code", "tests", "contract"), cells)))
    if not rows:
        errors.append(f"{MAP_PATH}: 표에 행이 없다")
    return rows, errors


def entries(cell):
    """테스트 칸 → [(테스트 ID, 라벨, 경우)]. 꼴이 틀린 조각은 (None, 조각, None)."""
    found = []
    for part in filter(None, (p.strip() for p in cell.split("<br>"))):
        match = TEST_ENTRY.fullmatch(part)
        found.append((match["id"], match["label"], match["case"]) if match else (None, part, None))
    return found


def test_functions(path, source):
    """[(라벨, 함수 이름, 「기능」 줄 match 또는 None, 경우 또는 None)] — 바로 위에 붙은 주석만 본다."""
    module = ".".join(PurePosixPath(path).with_suffix("").parts)
    lines = source.splitlines()
    found = []
    for node in ast.parse(source).body:
        if not isinstance(node, ast.ClassDef):
            continue
        for item in node.body:
            if not isinstance(item, ast.FunctionDef) or not item.name.startswith("test_"):
                continue
            index = min([item.lineno, *(d.lineno for d in item.decorator_list)]) - 2
            feature, case = None, None
            while index >= 0 and lines[index].strip().startswith("#"):
                comment = lines[index].strip()
                feature = FEATURE_LINE.fullmatch(comment) or feature
                match = CASE_LINE.fullmatch(comment)
                case = match["case"] if match else case
                index -= 1
            found.append((f"{module}.{node.name}.{item.name}", item.name, feature, case))
    return found


def format_errors(map_text=None):
    rows, errors = parse_map(read_map_text() if map_text is None else map_text)
    for row in rows:
        feature_id = row["feature"]
        feature = FEATURE_ID.fullmatch(feature_id)
        if not feature:
            errors.append(f"기능 ID 형식이 틀렸다: {feature_id}")
        if not CONTRACT_CELL.fullmatch(row["contract"]):
            errors.append(f"{feature_id}: 검증 기준 번호 칸은 「문제 N 번호」 또는 「없음」이다 — {row['contract']}")
        for test_id, label, _ in entries(row["tests"]):
            if test_id is None:
                errors.append(f"{feature_id}: 테스트 칸의 꼴이 틀렸다(ID → `라벨` (경우 → 정답)) — {label}")
                continue
            test = TEST_ID.fullmatch(test_id)
            if not test:
                errors.append(f"테스트 ID 형식이 틀렸다: {test_id}")
            elif feature and (test["domain"], test["number"]) != (feature["domain"], feature["number"]):
                errors.append(f"테스트 ID가 기능 ID와 다르다: {feature_id} 행의 {test_id}")
    return errors


def duplicate_errors(app, map_text=None, files=None):
    """매핑은 전체에서, 테스트 주석은 app의 테스트 폴더에서 본다."""
    rows, errors = parse_map(read_map_text() if map_text is None else map_text)
    files = read_test_files(app) if files is None else files
    for where, values in [
        ("매핑의 기능 ID", [row["feature"] for row in rows]),
        ("매핑의 테스트 ID", [test_id for row in rows for test_id, _, _ in entries(row["tests"]) if test_id]),
        (
            "테스트 주석의 테스트 ID",
            [f["test"] for path, source in files.items() for _, _, f, _ in test_functions(path, source) if f],
        ),
    ]:
        errors += [f"{where}가 겹친다: {value}" for value, count in Counter(values).items() if count > 1]
    return errors


def mismatch_errors(app, map_text=None, files=None):
    """주석 ↔ 매핑 ↔ 함수 이름이 같은 것을 가리키는지, 「기능」 · 「경우」 줄이 있는지 본다."""
    rows, errors = parse_map(read_map_text() if map_text is None else map_text)
    files = read_test_files(app) if files is None else files
    tests = {test[0]: (path, test) for path, source in files.items() for test in test_functions(path, source)}

    mapped = {}
    for row in rows:
        for test_id, label, case in entries(row["tests"]):
            if test_id is None or not label.startswith(f"{app}.tests."):
                continue
            mapped[test_id] = (row, label, case)
            if label not in tests:
                errors.append(f"{test_id}: 매핑에 적힌 테스트가 없다 — {label}")

    for label, (path, (_, name, feature, case)) in tests.items():
        if not case:
            errors.append(f"테스트 바로 위에 「# 경우: 입력 → 정답」 줄이 없다: {label}")
        if not feature:
            errors.append(f"테스트 바로 위에 「# 기능: 이름 (번호) · F-… · T-…」 줄이 없다: {label}")
            continue
        test_id = feature["test"]
        if test_id not in mapped:
            errors.append(f"{test_id}: 주석에 있는데 매핑에 없다 — {label}")
            continue

        row, mapped_label, mapped_case = mapped[test_id]
        contract = CONTRACT_CELL.fullmatch(row["contract"])
        number = (contract and contract["number"]) or NO_NUMBER
        for what, in_comment, in_map in [
            ("테스트", label, mapped_label),
            ("기능 ID", feature["feature"], row["feature"]),
            ("기능 이름", feature["name"], row["name"]),
            ("검증 기준 번호", feature["number"], number),
            ("경우", case, mapped_case),
        ]:
            if in_comment and in_comment != in_map:
                errors.append(f"{test_id}: {what}이(가) 다르다 — 주석 {in_comment}, 매핑 {in_map}")

        if contract and contract["number"]:
            if not name.startswith(f"test_{contract['number'].lower()}_"):
                errors.append(f"{test_id}: 함수 이름이 번호 {contract['number']}로 시작하지 않는다 — {name}")
            if not PurePosixPath(path).stem.startswith(f"test_{contract['problem']}_"):
                errors.append(f"{test_id}: 문제 {contract['problem']}의 테스트 파일이 아니다 — {path}")
    return errors
