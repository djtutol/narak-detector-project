# AGENTS.md

이 저장소는 `narak-detector` Agent Skill이다. 요구사항의 원본은 `docs/PROJECT.md`이고, 명세에 없는 결정은 `docs/adr/`에 ADR로 남긴다.

## 작업 규칙

- Python 표준 라이브러리만 쓴다. 의존성을 더하려면 ADR에 이유를 적는다(테스트용 `jsonschema`는 CI에서만 쓴다).
- 등급·상태 규칙을 바꾸면 `scripts/narak_lib.py`, `scripts/calculate_status.py`, `references/scoring-rubric.md`, `references/risk-taxonomy.md`, `tests/test_status.py`를 함께 고친다.
- 보고서 형식을 바꾸면 `schemas/report.schema.json`의 `schema_version`을 올리고, `examples/*.report.*`를 다시 생성한다:
  `python scripts/calculate_status.py examples/spend-10m.draft.json --extract examples/spend-10m.extract.json --content examples/spend-10m.md -o examples/spend-10m.report.json && python scripts/generate_report.py examples/spend-10m.report.json -o examples/spend-10m.report.md`
- 사용자에게 보이는 변경은 `CHANGELOG.md`의 "Unreleased"에 적는다. 스킬 버전(`VERSION`)과 `schema_version`의 관계, 버전을 올리는 규칙은 `docs/adr/0005-versioning.md`에 있다.
- 평가 사례(`tests/*_cases.jsonl`)는 실제 인물·사건을 쓰지 않는 가상 사례(`source: fictional`)이거나, 출처·시점·사용 권한을 기록한 검증 사례(`source: verified`)여야 한다. 모든 사례는 `publish_at`과 그 이전 시점의 `context_snapshot`을 가진다(미래 정보 누출 방지). 정치 관련 사례는 진영만 바꾼 쌍(`symmetric_with`)으로 넣는다.
- `SKILL.md`의 한 줄(문단)은 400자 이하다(`tests/test_pipeline.py`의 `SkillFileTests`, 근거는 그 테스트의 주석). 넘으면 지침 단위로 문단을 나눈다.
- 커밋 전에 `python -m unittest discover -s tests`가 통과해야 한다.
