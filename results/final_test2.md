### 최종 설정 평가 — test2.csv (30건)

설정: `{"_note": "2026-12-15 동결. test2(최종 검증 세트)를 보기 전에 커밋. 이후 이 설정과 query_rules.py, clarify.py, role.py는 수정하지 않는다.", "method": "hybrid", "embed_model": "sroberta", "alpha": 0.5, "expand_q": true, "filt": true, "text": "base", "spacing": false, "k": 5, "clarify_pool": 10}`

| 구분                 |   n |   최종 Top-1 |   최종 Top-3 |
|:-------------------|----:|-----------:|-----------:|
| 전체                 |  30 |         60 |       70   |
| seen=seen          |  10 |         50 |       60   |
| seen=unseen        |  20 |         65 |       75   |
| variant=colloquial |  15 |         60 |       73.3 |
| variant=nospace    |   5 |         40 |       60   |
| variant=standard   |  10 |         70 |       70   |

(포털 결과 미입력 — portal_rank 칸을 모두 채우면 포털 비교가 추가됨)

되묻기 1회 (후보 10개): 질문 25/30건, Top-1 60.0 → 60.0, Top-3 70.0 → 76.7

역할 매핑: 맞힘 50.0%, 보류 40.0%, 틀림 10.0%
