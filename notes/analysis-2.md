# 문제 2 회원가 — 원인 분석 (코드는 고치지 않았다)

## 1. 요청이 지나가는 길

| 순서 | 위치 | 하는 일 |
|---|---|---|
| 등급 선택 | `catalog/urls.py:11` → `shop_views.py:31-37` | 세션 `member_tier`에 등급 저장 |
| 공통 context | `catalog/context_processors.py:6-13` | `member_tier` · `show_member_price` · `cart_count` |
| 머리글 | `templates/base.html:57` → `partials/header_extra.html:11` | 골드면 「골드 회원 10% 할인」(글자를 직접 적음) |
| 목록 | `urls.py:9` → `views.py:27` → `product_list.html:22` → `templatetags/member.py:14-18` | 설정 할인율, 10원 미만 버림 |
| 상세 | `urls.py:10` → `shop_views.py:14-28` → `product_detail.html:9` | 설정 할인율, 10원 미만 버림(필터와 같은 식을 따로 적음) |
| 담기 | `urls.py:13` → `shop_views.py:41-50` | 세션 `cart`에 slug · 수량만 저장 |
| 장바구니 | `urls.py:12` → `shop_views.py:59-75` → `cart.html:13,15,20` | `0.9` + 10원 단위 반올림 |
| 주문 | `urls.py:15` → `shop_views.py:79-101` | `0.9` + 10원 미만 버림, `Order` · `OrderLine` 저장 |
| 주문 완료 | `urls.py:16` → `shop_views.py:104-106` → `order_complete.html:12,14,19` | 저장한 값을 그대로 보여 줌 |

## 2. 원인 — 회원가를 네 곳에서 따로 계산한다

| 곳 | 식 | 설정 | 끝자리 |
|---|---|---|---|
| 목록 `member.py:16-18` | `price * (100 - rate) // 100` | 읽음 | 버림 |
| 상세 `shop_views.py:17-19` | 같은 식 | 읽음 | 버림 |
| 장바구니 `shop_views.py:70` | `Decimal(price * 0.9).quantize(Decimal("1E1"), ROUND_HALF_UP)` | 안 읽음 | **반올림** |
| 주문 `shop_views.py:92` | `int(price * 0.9) // 10 * 10` | 안 읽음 | 버림 |

- 지금 금액이 다른 직접 원인은 장바구니의 반올림이다.
- 15%를 따라가지 않는 원인은 장바구니 · 주문 · 배너에 10%를 직접 적은 것이다.

## 3. 계산과 잰 값 대조 (골드 · 호두 깜빠뉴 4,350원 · 2개)

| 화면 | 계산 | 잰 값 | 같나 |
|---|---|---|---|
| 목록 · 상세 | 4350 × 90 // 100 = 3915 → 3915 − 5 = 3,910 | 3,910 | 같다 |
| 장바구니 단가 / 합계 | 4350 × 0.9 = 3915.0 → 391.5를 올림 392 → 3,920 / 7,840 | 3,920 / 7,840 | 같다 |
| 주문 | int(3915.0) // 10 × 10 = 3,910 / 7,820 | 7,820 | 같다 |
| 배너 | 글자 그대로 | 「골드 회원 10% 할인」 | 같다 |

- `4350 * 0.9`는 부동소수점에서도 정확히 3915.0이다. 부동소수점 오차는 원인이 아니다.
- 장바구니가 어긋나는 것은 할인한 값의 일의 자리가 5 이상일 때다. 일반 상품 정가는 50원 단위라(`catalog/seeding.py:92`) 이런 상품이 있다(계산).

15%로 덮어쓴 측정: 목록 · 상세 3,690(따름), 장바구니 3,920, 주문 3,910, 배너 10%(따르지 않음). 설정 참조 2곳, 하드코딩 3곳(`harness/results/2/measure-analyze.json`).

### 15%로 바꿀 때 고칠 곳 (4곳)

| 구분 | 위치 | 비고 |
|---|---|---|
| 설정 | `bakery/settings.py:69` | 운영팀이 바꾼다 |
| 계산 | `catalog/shop_views.py:70` | 숫자만 바꾸면 3,697.5 → 3,700원(규칙 3,690원) |
| 계산 | `catalog/shop_views.py:92` | |
| 화면 문구 | `templates/partials/header_extra.html:11` | |

`source_report()`의 하드코딩 3곳은 위의 계산 2 · 문구 1과 같다. 설정 참조 2곳(`shop_views.py:17`, `member.py:16`)은 자동으로 따라간다. 끝자리 규칙을 직접 적은 것은 이 검사가 잡지 않는다.

## 4. 고치는 방법 비교

| | A. 기존 필터 파일에 모으기 (추천) | B. 새 계산 모듈 |
|---|---|---|
| 방법 | `templatetags/member.py`에 `discount_rate`(설정 참조 1곳, 필터) · `member_price`를 두고 뷰가 가져다 쓴다. 배너는 `{% load member %}` + `{{ member_tier\|discount_rate }}%` | `catalog/pricing.py`에 두고 필터와 뷰가 가져다 쓴다 |
| 바꾸는 파일 | 3개: `member.py` · `shop_views.py` · `header_extra.html` | 4개: 위 3개 + `pricing.py` |
| 장점 | 파일이 적다. 목록 템플릿과 context를 안 바꾼다 | 금액 규칙이 화면 코드 밖에 있어 제약 2에 더 분명히 맞는다 |
| 위험 | 뷰가 templatetags 모듈을 가져다 쓰는 구조가 된다. 끝자리 규칙이 템플릿 필터 파일에 남는다 | 파일이 하나 늘어난다 |

추천은 A다. 파일이 적고, 지금 화면 값이 바뀌는 곳은 장바구니뿐이다(계산, 실행 안 함).

고칠 때 지킬 것:
- 일반 등급은 정가를 그대로 돌려준다(P1). 지금 `member_price`는 0%에도 10원 미만을 버리므로, 그대로 장바구니 · 주문에 쓰면 999원이 990원이 된다(계산).
- 정수 계산 뒤 10원 미만 버림(P2). 줄 = 단가 × 수량, 합계 = 줄의 합(P3).
- 설정값은 바꾸지 않는다(제약 3). 표시 형식과 화면 구성도 그대로 둔다(제약 4).
- `shop_views.py`의 쓰지 않게 되는 `Decimal` · `ROUND_HALF_UP` · `settings` import와 「10%」 주석을 정리한다.
- 이미 저장된 주문의 금액은 바뀌지 않는다.

## 5. 영향 범위

| 바꿀 곳 | 쓰는 화면 |
|---|---|
| `member.py:member_price` · `discount_rate` | 상품 목록 회원가 칸(`product_list.html:22`). 문제 1의 F-PRICING-008 테스트도 이 값을 읽는다 |
| `shop_views.product_detail` | 상품 상세. 문제 1의 F-CATALOG-006 · 007 · 008, F-COMMON-001도 이 함수를 실행한다 |
| `shop_views.cart_view` | 장바구니 |
| `shop_views.order_create` | 주문, 주문 완료 |
| `header_extra.html` | `base.html`을 쓰는 모든 화면(픽업 예약 포함). 공용이라 전체 테스트를 돌린다 |

지킬 기능 체크리스트(`notes/keep-2.md`)에 없는데 영향을 받는 기능: P2 · P3 · P4, 머리글의 회원 등급 선택(새 기능), 주문 저장과 장바구니 비우기(새 기능), 상품 상세의 재료 · 매장 재고 · 리뷰 표시(새 기능).
