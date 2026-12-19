# 기여 안내

- 평가 사례와 시험 자료에 실존 인물과 실제 사건을 넣지 않는다. 평가 사례(`tests/*_cases.jsonl`)는 가상 사례(`source: fictional`)로 쓰고, 예외는 출처·시점·사용 권한을 기록한 검증 사례(`source: verified`)뿐이다. 정치 관련 사례는 진영만 바꾼 쌍(`symmetric_with`)으로 넣는다. 자세한 규칙은 [`AGENTS.md`](AGENTS.md)에 있다.
- PR 전에 `python -m unittest discover -s tests`가 통과해야 한다. 시험 방법은 개발 안내의 [테스트](docs/DEVELOPMENT.md#테스트) 절에 있다.
- 사용자에게 보이는 변경은 `CHANGELOG.md`의 "Unreleased"에 적는다.
