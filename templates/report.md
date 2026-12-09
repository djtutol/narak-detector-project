# 나락 감지기 보고서

> 등급은 가장 심각한 발견 사항을 기준으로 한 표시이며 실제 논란 확률이 아닙니다. `no_material_risk_found`도 안전을 보증하지 않으며, 공개 여부는 사람이 결정합니다.

| 항목 | 값 |
|---|---|
| 상태 | `$status` $status_text |
| 등급 (최고 심각도) | $grade_text |
| 근거 신뢰도 | $confidence |
| 수동 검토 | $manual_text |
| 대상 | `$input_path` ($line_count줄) |
| 지역 / 플랫폼 / 예상 독자 | $market / $platform / $audience |
| 분석 시각 | $analyzed_at |
| 최신 이슈 검색 | $freshness_text |

## 공개 타이밍

$timing_section

$manual_review_section
## 발견 사항

$findings_section

## 항목별 평가

| 평가 항목 | 단계 (0~3) | 신뢰도 | 관련 발견 | 근거 요약 |
|---|---|---|---|---|
$dimension_rows

## 관점별 검토

$perspectives_section

## 한계

$limitations_section
