**확인한 결과**

기준 폴더는 `C:\EJ_WORK\3_공부자료\15_AI_파이프라인_AI_에이전트_코드_현대화\lab\module\app`이고, 아래 상대 경로는 모두 이 폴더 기준입니다. 검사 출력의 구분 기호는 콘솔 인코딩 때문에 깨져서 `—`로 옮겼습니다.

| 확인 | 결과 | 근거 (파일:줄 또는 출력 줄) |
|---|---|---|
| 범위 | 통과. 앱 코드는 수정 파일 3개만 바뀌었고 새 파일은 없습니다. 그 밖의 변경은 `notes/FEATURE_MAP.md`뿐입니다. 테스트, 검증 도구, 검증 기준, `bakery/settings.py`는 그대로입니다. | `[범위] 통과 — baseline-2 뒤 수정 파일 3개 중 3개 바뀜 · 범위 밖 0개 · 테스트와 검증 도구 그대로`. `git status`: `catalog/shop_views.py`, `catalog/templatetags/member.py`, `templates/partials/header_extra.html`, `notes/FEATURE_MAP.md` |
| 기능 | 통과. 「영향 범위」의 기능에 테스트가 없는 것은 없습니다. | `[영향 범위] 바꿀 코드 5곳 → 영향을 받는 기능 10개 · 그중 테스트가 없는 기능 0개`<br>`[회귀 테스트] 7개 중 7개 통과`<br>`[재현 테스트] 3개 중 3개 통과`<br>`[그 밖의 테스트] test_2_ids.py — 11개 중 11개 통과` |
| 기능 (전체 테스트, 추가 확인) | 52개 중 5개 실패. 모두 문제 3의 재현 테스트(`test_3_problem`)이고 `reservations/`는 바뀌지 않았습니다. 문제 2 수정과 무관합니다. 공용 함수를 쓰는 문제 1의 목록 회원가 테스트를 포함해 나머지는 통과했습니다. | `manage.py test`: `Ran 52 tests`, `FAILED (failures=5)`, 실패는 `test_c1_closed_weekday` 4건과 `test_c2_daily_limit` 1건. `check.py all`은 돌리지 않았습니다. |
| 요청 완료: 모든 화면의 골드 금액이 P1~P4대로 같다 | 충족 | P1~P4 회귀 테스트 통과. `장바구니 단가 3,920 → 3,910`, `상세 회원가 3,910`. C1 통과 |
| 요청 완료: 설정 한 곳만 바꾸면 다섯 화면이 따라간다 | 충족 | `설정 반영 화면 5/5`, `설정 참조 1곳 · 하드코딩 0곳`, 비교표의 `15%로 바꿀 곳 4 → 1` |
| 코드: 제약 사항과 공통 규칙 | 위반 없음. 할인율은 `member.py` 한 곳에서 읽습니다. 뷰와 템플릿에 할인율 숫자나 버림 규칙이 없고, 금액 표시 형식과 화면 구성도 그대로입니다. 테스트 값에 맞춘 분기는 없습니다. | `catalog/templatetags/member.py:14-26`, `catalog/shop_views.py:17,63,82`, `templates/partials/header_extra.html:11`, `bakery/settings.py:69`(변경 없음) |

**지적**

| 구분 | 파일:줄 | 무엇이 문제인가 | 고칠 방법 |
|---|---|---|---|
| 필수 수정 | 없음 | | |
| 참고 | `catalog/templatetags/member.py:23-24` | 일반 등급은 설정을 읽지 않고 정가를 돌려줍니다. 그래서 `MEMBER_DISCOUNT_RATES["basic"]`을 0이 아닌 값으로 바꿔도 금액은 바뀌지 않습니다. P1(일반은 정가)에는 맞는 동작입니다. | 고칠 필요는 없습니다. 운영 설정의 `basic` 값은 쓰이지 않는다는 점만 알아 두면 됩니다. |

---

## 두 번째 리뷰 (code-review 절차, 범위 `baseline-2...fixed-2`)

커밋 1개(`2b47474 문제 2 수정`). 코드를 읽어 확인했고 테스트와 `check.py`는 실행하지 않았습니다.

### Standards

**필수 수정:** 없음. 바뀐 앱 파일 3개는 `harness/CONTRACT-2.md`의 「수정 파일」과 일치합니다. 그 밖의 변경은 `notes/FEATURE_MAP.md`와 `notes/review-2.md`뿐입니다.

**참고** (모두 판단 사항)

1. `notes/FEATURE_MAP.md:41` (F-COMMON-002) — CLAUDE.md 「공통 규칙」 "바꾼 파일은 매핑에 고쳐 적고". 골드를 고르면 머리글이 `discount_rate`를 실행하는데(`templates/partials/header_extra.html:11`) 이 행의 코드 칸에 `catalog/templatetags/member.py:discount_rate`가 없습니다. `member.py`가 「공용」이라 선별 실행에는 지장이 없습니다. 고치려면 코드 칸에 추가합니다.
2. `catalog/shop_views.py:7` (smell: Feature Envy 가능성) — 뷰가 업무 계산 `member_price`를 템플릿 필터 모듈에서 가져옵니다. 계산을 `catalog/pricing.py` 같은 모듈로 옮기고 필터는 감싸기만 할 수 있습니다. 추천안이 파일 수를 줄이려 고른 방식이라 그대로 두어도 됩니다.
3. `catalog/shop_views.py:58-64`, `:78-85` (smell: Duplicated Code 가능성) — 장바구니와 주문이 「상품 찾기 · 단가 · 줄 금액」 반복을 각각 가집니다. 원래 있던 중복이라 이번에 고치지 않은 것은 타당합니다.

### Spec

**필수 수정:** 없음. P1~P4, 「장바구니 = 상세 = 주문」, 제약 1~4를 코드로 확인했고 요청에 없는 동작은 없습니다.

**참고**

1. `catalog/templatetags/member.py:23-24` — 제약 1 "할인율은 운영 설정 `MEMBER_DISCOUNT_RATES` … 한 곳에서 정한다". `basic`이면 설정을 읽지 않고 정가를 돌려주므로 설정의 `"basic"` 값을 바꿔도 금액에 반영되지 않습니다. P1(일반은 정가)에는 맞아 위반은 아닙니다.

**결론:** Standards 필수 0 · 참고 3 (가장 큰 것: 가격 계산이 `templatetags`에 있는 구조). Spec 필수 0 · 참고 1 (일반 등급 설정값을 읽지 않음, 위반 아님).
