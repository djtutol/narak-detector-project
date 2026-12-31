"""분석 초안(draft) JSON에서 상태, 등급, 최고 심각도, 신뢰도를 결정적으로 계산한다.

사용:
    python scripts/calculate_status.py draft.json --extract extract.json --content post.md -o report.json

--content는 원문 파일이다. 계산 단계가 원문을 직접 다시 읽어 extract.json(--extract)의 해시·줄 번호·
텍스트·개인정보 후보가 한 글자라도 다르면 실패한다. 원문 파일을 열 수 없으면 content_property 지적을
판정에 쓰지 않고 한계에 적는다. 검증한 원문으로 content_property 인용을 대조하고, 실제로 보낸 검색어
(freshness.queries)를 check-queries와 같은 규칙으로 다시 검사한다(ADR 0004).
기준 문서가 자막 파일(.srt, .vtt)이면 시간 위치의 인용을 그 구간 안에 온전히 든 자막 칸의 본문으로 대조하고, 자막 기준
검토라는 한계 문장을 넣는다(ADR 0011). 깨진 자막 원문은 초안 검증 실패(1)다.
이미지 입력(input.kind image, ADR 0013)이면 --image로 이미지 파일을 다시 넘긴다. 계산 단계는 각 파일을 읽어 추출본의
images(SHA-256, 크기, 형식, 메타데이터 종류)와 대조하고, 다르면 실패한다(1). 넘기지 않았거나 열 수 없는 이미지는 경고를
쓰고 대조하지 못했다고 한계에 적는다. 옮겨 적은 문서(에이전트가 읽은 글자)에서 찾은 확정 식별자의 지적은 사람이 원본
이미지를 확인한 기록(findings[].human_check)이 없으면 수동 검토로 넘기고 판정 심각도를 high로 제한한다(소유자 결정 2).
이미지마다 에이전트가 QR 코드를 확인한 결과(input.media[].qr_check)를 받는다. 채우지 않았거나 지운 칸은 확인하지 않은
것으로 보아 한계에 적고 no_material_risk_found를 내지 않는다(ADR 0017).
영상 속 QR 코드 확인(ADR 0018)이면 --video-sheets로 모음 사진 폴더를, --video로 영상을 다시 넘길 수 있다. 계산 단계는 모음
사진과 장면 기록(times.txt, duration.txt)을 다시 읽어 추출본과 대조하고, 모음 사진마다의 qr_check로 영상의 QR 코드 확인
결과(영상 항목의 qr_check, 계산 필드)를 채운다. 영상은 QR 코드만 띄엄띄엄 본 것이라 no_material_risk_found를 내지 않는다.
추출본(pii_candidates)에 확정 식별자(전화번호, 이메일, 주민등록번호)가 있으면 초안이 수동 검토 사유를 비워도
personal_information 사유를 남긴다. 초안·지적·이미지 메타데이터 같은 다른 출처가 그 사유를 내지 않았을 때만 출처 "extract"로
더한다. 추출기가 확정한 신호는 초안이 약하게 만들 수 없다(이슈 #65, ADR 0014).
남의 저작물 확인(copyright_check, ADR 0019)은 모든 입력에서 받는다. not_checked이거나 0.11 초안에서 칸이 빠졌으면 한계에
적고 no_material_risk_found를 내지 않는다. property third_party_work 지적은 심각도 low이면 수동 검토 사유를 받지 않는다.

상태는 가중 평균이 아니라 가장 심각한 발견 사항(finding)으로 정한다.
숫자 점수는 쓰지 않는다(ADR 0002). 산술은 정수와 시각 비교뿐이다.

출처(evidence) 하나에 문제가 있으면 그 출처만 finding의 excluded_evidence로 옮기고 계속한다.
판정에 쓸 근거가 없는 finding은 withheld_findings로 옮기고 계속한다. 보고서와 표준 출력·오류에는 개인정보
후보를 통일 표기([전화번호] 등)로 가려 쓴다. 이 계산이 스스로 넣는 한계 문장(ToolText)은 원문에서 온 글자가
없어 가리지 않는다. 추출기가 초안에 넣은 지시 의심 한계도 원문을 검증한 실행에서 그 원문으로 다시 만든 문장과
글자가 정확히 같을 때만 같게 다룬다(이슈 #52).

종료 코드(ADR 0007, narak_cli):
    0  보고서를 썼다.
    1  초안 검증 실패. 초안·추출본의 형식(스키마), 초안 수준의 값(공개 시각, 검색 시각 등), 구조 규칙(중복 ID,
       없는 ID 참조 등), 원문 무결성이 틀렸다. 표준 오류에 "draft: "로 시작하는 줄로 이유를 쓴다. 초안을 고친다.
       원문 파일을 열었지만 UTF-8이 아니어도 1이다("draft: 원문(--content)을 UTF-8로 읽을 수 없다"). 원문 파일을 확인한다.
    2  실행 오류. 인자 오류는 "usage:"로 시작하는 여러 줄이다. 초안·추출본 파일을 읽을 수 없음
       ("오류: 파일을 읽을 수 없다: "), JSON 형식이 아님, -o에 쓸 수 없음("오류: 파일을 쓸 수 없다: ")은
       표준 오류 전체가 "오류: "로 시작하는 한 줄이다.
원문(--content) 파일을 열 수 없는 것(없음, 폴더, 권한)은 오류가 아니다. 경고를 쓰고 계속한다(ADR 0004).
이 경고와 검색어·보류 참고는 보고서를 쓴 뒤에만 낸다. 그래서 1이면 표준 오류의 모든 줄이 "draft: "로,
2이면 "오류: "나 "usage:"로 시작한다.
"""

from __future__ import annotations

import bisect
import copy
import re
import sys
from datetime import datetime
from pathlib import Path

from extract_content import content_text, extract_bytes, injection_limitation
from narak_lib import (
    CONFIDENCE_ORDER,
    CONTENT_PROPERTY_REASON,
    LEGACY_SCHEMA_VERSIONS,
    LOW_SEVERITY_NO_REASON_PROPERTIES,
    PRE_COPYRIGHT_SCHEMA_VERSIONS,
    PRE_QR_SCHEMA_VERSIONS,
    RECHECK_GAP,
    REQUIRED_WINDOWS,
    SCHEMA_VERSION,
    SEVERITY_ORDER,
    SEVERITY_OUTCOME,
    SOURCE_ERRORS,
    UNPROVABLE_SEVERITY_CAP,
    duplicates,
    duration_text,
    excluded_entry,
    has_visible_text,
    iso,
    load_schema,
    norm_market,
    parse_datetime,
    parse_source,
    published_after,
    reference_tz,
    span_text,
    utf8_stdio,
    validate,
)
from narak_cli import (
    EXIT_CHECK_FAILED,
    EXIT_OK,
    ArgumentParser,
    FileReadError,
    error_line,
    read_json_file,
    run_guarded,
    write_json,
)
from narak_image import MAX_IMAGES, ImageError, image_record, metadata_text, read_image_file
from narak_video import (
    GAP_FACTOR,
    GRID,
    ONE_VIDEO,
    VideoSheetError,
    hash_video,
    is_sheet_name,
    sampling_record,
    scan_folder,
    sheet_record,
    single_video_args,
    stamp_text,
)
from narak_subtitle import FORMAT_LABELS, SubtitleError, cue_quote_text, cues_in_range, parse_subtitle, subtitle_format
from narak_text import (
    IDENTIFIER_KINDS,
    MIN_QUOTE_CHARS,
    PLACEHOLDERS,
    display_url,
    iter_quote_matches,
    known_names,
    mask_pii,
    mask_query,
    match_quote,
    query_problems,
    quote_spans,
)


class ToolText(str):
    """이 계산이 스스로 넣는 한계 문장. 출력 가림을 하지 않는다(이슈 #52).

    서식 자리에는 정수, 검증을 거친 finding ID(F000 형식), 고정된 조사 구간 이름, 심각도 이름, 정수 밀리초에서 만든
    시간 표시(span_text)만 들어간다.
    추출기의 지시 의심 한계(줄 번호만 들어간다)는 mark_extractor_limitation이 검증한 원문에서 다시 만들어 표시한다.
    초안에서 온 한계는 str이라 가린다. 초안의 한계가 이 계산이 넣은 문장과 글자까지 같으면 한 줄로 합쳐지고
    (_merge_limitations) 도구의 문장으로 남는다.
    """

    def format(self, *args, **kwargs) -> "ToolText":
        return ToolText(super().format(*args, **kwargs))


LIMIT_COMMUNITY = ToolText(
    "커뮤니티 실시간 여론(더쿠, 디시인사이드, 네이트판, X 등)은 일반 웹 검색으로 잘 잡히지 않는다."
    " 이 보고서는 검색으로 확인한 공개 보도와 원문 분석에 근거한다."
)
LIMIT_NO_WEB = ToolText("최신 이슈 검색을 하지 못해(web_verified=false) 공개 시점의 사회적 맥락을 확인하지 못했다.")
LIMIT_NO_AS_OF = ToolText("검색 시각(freshness.as_of)이 없어 맥락의 최신성을 확인할 수 없다.")
LIMIT_NO_QUERIES = ToolText("실제로 보낸 검색어(freshness.queries)가 기록되지 않았다(공백만 있는 검색어는 무시).")
LIMIT_MISSING_WINDOWS = ToolText("필수 조사 구간 {missing}을(를) 조사하지 않았다(freshness.windows_checked).")
LIMIT_NO_SOCIAL = ToolText("시의성 및 사회적 맥락 항목을 검토하지 못했다(level=null).")
LIMIT_RECHECK = ToolText("검색 시점이 공개 예정 시각보다 24시간 넘게 이르다. 공개 직전에 다시 검사해야 한다.")
LIMIT_PUBLISH_ASSUMED = ToolText("공개 예정 시각이 주어지지 않아 분석 시점을 공개 시각으로 가정했다.")
LIMIT_TZ_ASSUMED = ToolText("시간대가 없는 공개 시각을 한국 시간(KST, +09:00)으로 가정했다.")
# 지원 범위는 docs/LIMITS.md와 SKILL.md의 "한국어 콘텐츠를 한국에 공개하는 경우" 문구와 같은 뜻으로 적는다(이슈 #21).
LIMIT_MARKET_NOT_KR = ToolText(
    "대상 지역(market)이 KR이 아니다. 개인정보 후보 감지(이메일 말고는 한국 형식만)와 맥락 조사 기준은 한국 기준이고,"
    " 지정한 지역의 기준으로 바뀌지 않았다."
)
LIMIT_QUERY_VIOLATIONS = ToolText(
    "실제로 보낸 검색어 {count}개({indexes}번째)가 검색어 규칙(원문 30자 이상 복사, 개인정보 형식, 80자 초과)을"
    " 어겼다(freshness.query_violations). 미공개 원문이나 개인정보가 검색 서비스로 나갔을 수 있다."
)
LIMIT_SOURCE_UNVERIFIED = ToolText(
    "원문 파일을 다시 읽지 못해 원문 무결성을 확인하지 못했다. 원문 자체의 문제(content_property) 지적은"
    " 판정 근거로 쓰지 않았다."
)
# 이미지 입력: 화면 지적(image_region)은 원문 없이도 판정에 남는다. 원문을 읽지 못해 빼는 것은 줄 위치의 content_property다.
LIMIT_SOURCE_UNVERIFIED_IMAGE = ToolText(
    "원문 파일을 다시 읽지 못해 원문 무결성을 확인하지 못했다. 옮겨 적은 문서의 줄 위치에 있는 원문 자체의 문제"
    "(content_property) 지적은 판정 근거로 쓰지 않았다."
)
LIMIT_WITHHELD = ToolText("근거가 부족한 지적 {count}개({ids})를 판정에서 뺐다(withheld_findings).")
LIMIT_UNPROVABLE = ToolText(
    "원문만으로 코드가 입증할 수 없는 지적({ids})은 수동 검토로 넘기고 판정 심각도를 {cap}로 제한했다."
    " 자동 보류는 인용 범위에 확정 식별자(전화번호, 이메일, 주민등록번호)가 있을 때만 한다."
)
LIMIT_SUGGESTION_WITHHELD = ToolText("시점 조정 제안의 근거 finding이 모두 보류되어 제안을 뺐다.")
LIMIT_QUERIES_UNVERIFIED = ToolText(
    "원문을 다시 읽지 못해 검색어에 든 이름을 확인할 수 없어, 보낸 검색어는 개수만 남기고 내용은 가렸다."
)
QUERY_UNVERIFIED = "[원문 미확인 검색어]"
# 미디어 입력 형식(schema_version 0.7, ADR 0010). 서식 자리에는 계산한 시간 표시, 정수, 검증한 finding ID만 들어간다.
LIMIT_COVERAGE = ToolText(
    "검토 범위가 전체가 아니다({detail}, coverage). 보지 않은 부분의 위험은 판정에 들어 있지 않아"
    " no_material_risk_found를 내지 않는다."
)
LIMIT_COVERAGE_NO_TIME = ToolText(
    "음성·영상(input.media의 audio, video)이 있는데 검토한 시간 범위(coverage.duration_ms, reviewed_ranges)가 없다."
    " 적지 않은 범위를 전체 확인으로 치지 않아 no_material_risk_found를 내지 않는다."
)
LIMIT_COVERAGE_DECLARED = ToolText(
    "검토 범위(coverage)의 전체 길이, 본 구간, 장면 수는 초안에 적힌 기록이다. 계산 단계는 그 범위를 실제로 봤는지"
    " 확인하지 못한다."
)
_DERIVED_RECORD = (
    " 도구, 모델, 버전, 만든 시각은 초안에 적힌 기록이라 확인하지 못했고, 문서가 원본 미디어와 맞는지(오인식, 빠진 말)도"
    " 대조하지 않았다."
)
LIMIT_DERIVED_VERIFIED = ToolText(
    "인용 대조의 기준 문서는 다른 도구가 미디어에서 만든 파생 문서다(input.derived_from). 계산 단계는 원문 파일(--content)을"
    " 읽어 그 해시가 초안에 적힌 파생 문서 해시(document_sha256)와 같은 것을 확인했다." + _DERIVED_RECORD
)
LIMIT_DERIVED_DECLARED = ToolText(
    "인용 대조의 기준 문서는 다른 도구가 미디어에서 만든 파생 문서다(input.derived_from). 원문 파일(--content)을 읽지 못해"
    " 기준 문서 파일은 확인하지 못했다. 초안과 추출본에 적힌 해시끼리(document_sha256, input.sha256, 추출본을 넘겼으면 그"
    " sha256)만 같다." + _DERIVED_RECORD
)
DERIVED_LIMITATIONS = (str(LIMIT_DERIVED_VERIFIED), str(LIMIT_DERIVED_DECLARED))
LIMIT_SCREEN = ToolText(
    "화면 위치(장면 frame, 이미지 영역 image_region)의 지적({ids})은 코드가 화면을 확인할 수 없어 수동 검토로 넘겼고"
    " 판정 심각도를 {cap}로 제한했다. 그 지적만으로는 공개 보류가 되지 않는다(ADR 0009 결정 3)."
)
# 남의 저작물 확인(copyright_check, ADR 0019). 서식 자리에는 finding ID만 들어간다.
LIMIT_COPYRIGHT_SCOPE = ToolText(
    "남의 저작물(표지, 포스터, 캐릭터, 남의 사진·그림, 영화·방송 장면, 남의 글 캡처, 가사, 긴 인용, 출처 없이 옮긴 글·요약)이"
    " 보이거나 들어 있는지는 에이전트가 원문과 이미지를 보고 적은 것이고 계산 단계는 확인하지 못했다. 이 스킬은 저작물 인식"
    " 서비스를 쓰지 않고 침해 여부를 판단하지 않는다. 찾지 못했다는 것이 저작권 문제가 없다는 뜻이 아니다."
)
LIMIT_COPYRIGHT_NOT_CHECKED = ToolText(
    "남의 저작물이 보이거나 들어 있는지 확인하지 못했다(copyright_check). 그런 것이 있어도 이 판정에 들어 있지 않아"
    " no_material_risk_found를 내지 않는다."
)
LIMIT_COPYRIGHT_LOW = ToolText(
    "심각도 low인 남의 저작물 지적({ids})은 출처 적기처럼 작성자가 직접 고칠 수 있는 것으로 보아 수동 검토 사유를 붙이지"
    " 않았다. 화면 지적이어도 같다(ADR 0019)."
)
LIMIT_MEDIA_UNVERIFIED = ToolText(
    "미디어 파일(input.media)의 해시와 크기는 초안에 적힌 값이다. 계산 단계는 미디어 파일을 읽지 않아 파일과 대조하지"
    " 않았고, 이미지 영역은 적힌 크기 안에 있는지만 확인했다."
)
# 자막 파일 입력(이슈 #45, ADR 0011). 서식 자리 없는 고정 문장이다.
LIMIT_SUBTITLE = ToolText(
    "자막 파일(SRT, VTT)의 글자를 기준으로 검토했다. 영상의 화면과 소리는 보지 않았고, 자막의 시간이 실제 영상과 맞는지와"
    " 자막이 실제로 한 말과 같은지는 확인하지 못했다."
)
# 이미지 입력(이슈 #46, ADR 0013). 서식 자리에는 검증한 finding ID, 미디어 ID(M000 형식), 심각도 이름,
# 고정된 메타데이터 종류 이름(narak_image.METADATA_LABELS)만 들어간다.
LIMIT_IMAGE = ToolText(
    "이미지 입력은 에이전트(호스트의 모델)가 이미지를 보고 옮겨 적은 글자 문서와 화면 지적을 기준으로 검토했다. 에이전트가 본"
    " 결과이며, 사람이 그 장면을 확인해야 한다. 계산 단계는 이미지의 화소를 해석하지 않아, 옮겨 적은 글자가 이미지와 맞는지,"
    " 빠진 글자가 없는지, 화면 지적이 그 영역에 실제로 있는지 확인하지 못했다."
)
LIMIT_IMAGE_FILES_VERIFIED = ToolText(
    "이미지 파일({ids})은 계산 단계가 --image로 다시 읽어 SHA-256, 크기, 형식, 메타데이터 종류가 추출본(images)과 같은 것을"
    " 확인했다."
)
LIMIT_IMAGE_FILES_UNVERIFIED = ToolText(
    "이미지 파일({ids})은 계산 단계가 읽지 못해(--image로 넘기지 않았거나 열 수 없음) 추출본(images)에 적힌 해시, 크기,"
    " 메타데이터 종류와 대조하지 못했다."
)
LIMIT_IMAGE_METADATA = ToolText(
    "이미지 {id}에 개인정보가 될 수 있는 메타데이터가 있다: {kinds}. 값은 산출물에 적지 않았다. 공개 전에 메타데이터를 지운"
    " 사본을 쓰는지 확인한다(수동 검토 사유 personal_information, 출처 {id})."
)
LIMIT_IMAGE_METADATA_SCOPE = ToolText(
    "이미지 메타데이터는 PNG의 eXIf·글자 덩어리(tEXt, zTXt, iTXt)·tIME·그 밖의 보조 덩어리와 JPEG의 화상 자료 앞 자리(EXIF,"
    " XMP, IPTC, 주석, 그 밖의 APP 자리)가 있는지와 EXIF의 일부 태그 번호만 확인했다. XMP, IPTC, 제조사 고유 자료의 내용,"
    " EXIF 값 자체의 유효성, 색 프로필(PNG iCCP, JPEG ICC_PROFILE)과 JFXX 안쪽, JPEG 화상 자료 뒤의 자료는 해석하지 않았다."
)
# 이미지마다의 QR 코드 확인(input.media[].qr_check, ADR 0017). 서식 자리에는 미디어 ID만 들어간다.
LIMIT_QR_SCOPE = ToolText(
    "QR 코드가 있는지와 그 위치, 쓰임은 에이전트가 이미지를 눈으로 보고 적은 것이고 계산 단계는 확인하지 못했다. 작거나"
    " 흐리거나 가려진 QR은 놓칠 수 있어, 찾지 못했다는 것이 없다는 보장은 아니다. 이 스킬은 QR을 해독하지 않는다."
)
LIMIT_QR_NOT_CHECKED = ToolText(
    "이미지({ids})에 QR 코드가 있는지 확인하지 못했다(input.media[].qr_check). 입장권, 송금, 와이파이, 로그인 QR이 보여도 이"
    " 판정에 들어 있지 않아 no_material_risk_found를 내지 않는다. 사람이 그 이미지를 보고 QR 코드가 있는지 확인한다."
)
LIMIT_QR_UNRECORDED = ToolText(
    "이미지({ids})의 QR 코드 확인 결과가 초안에 없다(schema_version 0.8까지의 초안). QR 코드가 없다는 뜻이 아니다."
)
# 영상 속 QR 코드 확인(ADR 0018). 서식 자리에는 미디어 ID(M000 형식), 정수, 계산한 시각 표시(stamp_text)와 간격 표시만
# 들어간다.
LIMIT_VIDEO_SCOPE = ToolText(
    "영상({id})은 ffmpeg가 약 {interval} 간격으로 뽑은 장면 {frames}개(모음 사진 {sheets}장)에서 QR 코드만 봤다. 소리와"
    " QR 코드가 아닌 화면 내용(글자, 사람, 장면)은 검토하지 않았고 장면 사이는 보지 않아, 이 결과만으로"
    " no_material_risk_found를 내지 않는다."
)
LIMIT_VIDEO_MISSES = ToolText(
    "영상의 QR 코드 확인에서 놓칠 수 있는 것: 간격({interval})보다 짧게 나온 QR 코드, 모음 사진의 한 칸에서 작게 보이는 QR"
    " 코드(측정한 가장 작은 크기는 1920x1080 화면에서 한 변 약 70픽셀이고 그보다 작은 것은 시험하지 않았다), 빠르게"
    " 움직이거나 흐리거나 가려진 QR 코드. 찾지 못했다는 것은 이 장면들에서 찾지 못했다는 뜻이고 없다는 보장이 아니다."
    " 반대로 QR 코드처럼 생긴 다른 무늬(위치 표시 네모만 흉내 낸 무늬, 무작위 격자 등)를 QR 코드로 적을 수도 있다."
)
LIMIT_VIDEO_LINK = ToolText(
    "모음 사진이 그 영상에서 나왔는지와 장면 시각 기록(times.txt)이 실제 영상과 맞는지는 계산 단계가 확인하지 못한다(영상을"
    " 풀지 않는다). 장면 시각은 모음 사진에 찍힌 값과 같은 기록이고, QR 코드는 앞뒤 장면 사이에도 나왔을 수 있다."
)
LIMIT_VIDEO_FILE_VERIFIED = ToolText(
    "영상 파일({id})은 계산 단계가 --video로 다시 읽어 SHA-256과 크기가 추출본(video)과 같은 것을 확인했다."
)
LIMIT_VIDEO_FILE_UNVERIFIED = ToolText(
    "영상 파일({id})은 계산 단계가 읽지 않아(--video를 넘기지 않았거나 열 수 없음) 추출본(video)에 적힌 해시와 대조하지 못했다."
)
LIMIT_SHEETS_VERIFIED = ToolText(
    "모음 사진 {done}장(폴더에 있던 {total}장 중)은 계산 단계가 --video-sheets로 다시 읽어 해시, 크기, 장면 시각이"
    " 추출본과 같은 것을 확인했다."
)
LIMIT_SHEETS_UNVERIFIED = ToolText(
    "모음 사진({ids})은 계산 단계가 읽지 못해(--video-sheets를 넘기지 않았거나 열 수 없음) 추출본과 대조하지 못했다. 그래서"
    " 영상의 QR 코드 확인을 \"찾지 못함\"으로 적지 않는다."
)
LIMIT_SHEETS_MISSING = ToolText(
    "모음 사진 {numbers}번째 장이 폴더에 없어 그 장면({spans})은 보지 않았다. 그래서 영상의 QR 코드 확인을 \"찾지 못함\"으로"
    " 적지 않는다. 같은 ffmpeg 명령으로 빈 폴더에 다시 만든다."
)
LIMIT_SAMPLING_GAPS = ToolText(
    "뽑은 장면 기록에 간격({interval})의 두 배보다 긴 빈 구간이 있어 그 구간({spans})의 화면은 보지 않았다. 장면 기록이나 모음"
    " 사진이 일부만 남았을 수 있어, 이 구간이 있으면 영상의 QR 코드 확인을 \"찾지 못함\"으로 적지 않는다(이미 찾은 QR 코드는"
    " 그대로 둔다). 같은 ffmpeg 명령으로 빈 폴더에 다시 만든다. 화면이 멈춘 동안 장면을 만들지 않는 영상(가변 프레임률의 화면"
    " 녹화 등)이나 소리가 영상보다 긴 파일에서도 이렇게 나올 수 있으니, 그 구간은 사람이 영상을 직접 본다."
)
LIMIT_SHEETS_NOT_CHECKED = ToolText(
    "모음 사진({ids})에서 QR 코드를 확인하지 못했다(장면 {spans}). 그래서 영상의 QR 코드 확인을 \"찾지 못함\"으로 적지 않는다."
    " 그 사진을 보거나, 사람이 그 시각의 영상을 보고 QR 코드가 있는지 확인한다."
)
LIMIT_MACHINE_ID = ToolText(
    "에이전트가 이미지에서 옮겨 적은 글자(기계 인식 결과)의 확정 식별자가 인용 범위에 든 지적({ids})은 근거 유형과 관계없이,"
    " 인식이 틀렸을 수 있어 수동 검토(personal_information)로 넘기고 판정 심각도를 {cap}로 제한했다. 사람이 원본 이미지를"
    " 확인한 기록(findings[].human_check)이 있으면 이 제한을 두지 않아, 그 지적이 critical이고 다른 판정 요건이 맞을 때 공개"
    " 보류가 된다(ADR 0009 결정 3의 보충, 소유자 결정 2)."
)
LIMIT_HUMAN_CHECKED = ToolText(
    "지적({ids})은 사람이 원본 이미지를 확인했다는 기록(findings[].human_check)이 있어, 인용 범위의 확정 식별자를 텍스트"
    " 입력과 같이 판정에 썼다. 계산 단계는 그 확인이 실제로 있었는지와 누가 했는지, 그 줄의 글자가 기록이 가리키는 이미지에"
    " 있는지 검증하지 못한다(초안에 적힌 기록이다)."
)
LIMIT_MACHINE_ID_FALLBACK = ToolText(
    "지적({ids})은 인용이 지정한 줄에서 확정 식별자를 포함해 맞지 않아, 인용 자체의 글자, 문서의 다른 위치에서 식별자에 맞은"
    " 자리, 위치한 줄 전체(원문을 읽지 못했으면 추출본의 후보와 줄 글자, 그것으로도 확인할 수 없으면 식별자가 있는 것으로)로"
    " 확정 식별자가 있다고 보았다(대체 검사). 인용이 다른 줄에 있으면 위치를 그 줄로 바로잡는다. 식별자와 관계없는 지적이면"
    " 짧은 문구보다 맥락을 더 인용하고 위치를 바로 적는다."
)
LIMIT_LOOSE_QUOTE = ToolText(
    "지적({ids})은 원문(--content) 없이 계산했고, 인용에 가림 표시가 있거나 지정한 줄의 추출본 글자와 그대로 맞지 않거나"
    " 다른 줄에도 맞아 인용이 가리키는 글자를 확인하지 못했다. 사람이 원본 이미지를 확인한 기록(findings[].human_check)이"
    " 없으면 판정 심각도를 {cap}로 제한하고 수동 검토(personal_information)로 넘긴다. 원문을 함께 넘기거나, 지정한 줄의"
    " 글자를 가림 없이 그대로(가려진 자리는 `[이름]` 같은 통일 표기 그대로) 인용한다."
)
# 이미지 대조와 기계 인식 판정의 계산 문장. 이전 보고서를 초안으로 다시 넣었을 때 글자가 같은(ID만 다른) 초안 한계는 받지
# 않고 이번 실행의 문장만 넣는다(파생 문서의 두 문장과 같은 방식, run).
_ID_LIST = {"ids": "M[0-9]{3}(?:, M[0-9]{3})*"}
_FINDING_LIST = {"ids": "F[0-9]{3}(?:, F[0-9]{3})*", "cap": re.escape(UNPROVABLE_SEVERITY_CAP)}


def _tool_pattern(template: str, fields: dict) -> re.Pattern:
    parts = re.split(r"\{(\w+)\}", template)
    return re.compile("".join(re.escape(x) if i % 2 == 0 else fields[x] for i, x in enumerate(parts)))


# 이 PR의 이전 판(a028cb7, 936e70a)이 쓴 대체 검사 문장. 그 보고서를 초안으로 다시 넣으면 새 문장과 겹치지 않게 지운다.
_LEGACY_MACHINE_ID_FALLBACK = (
    "지적({ids})은 인용이 지정한 줄에서 확정 식별자를 포함해 맞지 않아, 인용 자체의 글자나 위치한 줄 전체(원문을 읽지 못했으면"
    " 추출본의 후보와 줄 글자, 그것으로도 확인할 수 없으면 식별자가 있는 것으로)로 확정 식별자가 있다고 보았다(대체 검사)."
    " 식별자와 관계없는 지적이면 짧은 문구보다 맥락을 더 인용하고 위치를 바로 적는다."
)
_ANY = r"[^\n]+?"


def _video_pattern(template: str) -> re.Pattern:
    return _tool_pattern(template, {k: _ANY for k in re.findall(r"\{(\w+)\}", template)})


IMAGE_COMPUTED_PATTERNS = (
    _tool_pattern(LIMIT_IMAGE_FILES_VERIFIED, _ID_LIST),
    _tool_pattern(LIMIT_IMAGE_FILES_UNVERIFIED, _ID_LIST),
    _tool_pattern(LIMIT_QR_NOT_CHECKED, _ID_LIST),
    _tool_pattern(LIMIT_QR_UNRECORDED, _ID_LIST),
    _tool_pattern(LIMIT_MACHINE_ID, _FINDING_LIST),
    _tool_pattern(LIMIT_HUMAN_CHECKED, _FINDING_LIST),
    _tool_pattern(LIMIT_MACHINE_ID_FALLBACK, _FINDING_LIST),
    _tool_pattern(_LEGACY_MACHINE_ID_FALLBACK, _FINDING_LIST),
    _tool_pattern(LIMIT_LOOSE_QUOTE, _FINDING_LIST),
    *(_video_pattern(t) for t in (LIMIT_VIDEO_SCOPE, LIMIT_VIDEO_MISSES, LIMIT_VIDEO_FILE_VERIFIED,
                                  LIMIT_VIDEO_FILE_UNVERIFIED, LIMIT_SHEETS_VERIFIED, LIMIT_SHEETS_UNVERIFIED,
                                  LIMIT_SHEETS_MISSING, LIMIT_SHEETS_NOT_CHECKED, LIMIT_SAMPLING_GAPS)),
    _video_pattern(LIMIT_VIDEO_LINK),
)
CRITICAL_NO_REASON = (
    "{id}: critical finding인데 그 finding에 묶인 수동 검토 사유가 없다(초안의 manual_review.reasons 또는"
    " 그 finding의 content_property 자동 사유). 수동 검토 사유를 채운다"
)

COMPUTED_PLACEHOLDERS = {
    "status": "insufficient_evidence",
    "grade": None,
    "max_severity": "none",
    "confidence": "low",
}


WARN_AFTER_CUTOFF = "판정 기준 시각({cutoff}) 이후에 게시되어 판정 근거에서 제외했다"
WARN_UNDATED = "게시일(published_at)을 확인할 수 없어 판정 근거에서 제외했다(기록에는 남긴다)"


def judgment_cutoff(draft: dict) -> datetime:
    """판정에 쓸 수 있는 자료의 게시 시각 상한: 공개 시각, 검색 시각, search_before 중 가장 이른 것."""
    market = norm_market(draft["market"])
    fr = draft["freshness"]
    points = [parse_datetime(draft["timing"]["publish_at"], market=market)]
    for key in ("as_of", "search_before"):
        if fr.get(key):
            points.append(parse_datetime(fr[key], market=market))
    return min(points)


def ineffective_reason(ev: dict, cutoff: datetime, draft: dict) -> str | None:
    """형식은 맞는 출처를 판정 근거로 쓸 수 없으면 그 이유, 쓸 수 있으면 None.

    형식 검사는 isolate_evidence가 이미 했다. 여기서는 게시 시점과 판정 기준 시각만 본다.
    게시일이 없는 출처는 기준 시각 이전 게시인지 알 수 없어 늘 판정 근거에서 뺀다(ADR 0004).
    """
    published = parse_source(ev)["published"]
    if published is None:
        return WARN_UNDATED
    market = norm_market(draft["market"])
    publish_at = parse_datetime(draft["timing"]["publish_at"], market=market)
    if published_after(published, cutoff, reference_tz(market, publish_at)):
        return WARN_AFTER_CUTOFF.format(cutoff=iso(cutoff))
    return None


def evidence_problem(ev, ev_schema: dict) -> str | None:
    """출처 하나가 보고서에 남을 수 있는지. 모든 필드를 parse_source와 evidence 스키마로 본다."""
    try:
        parse_source(ev)
    except SOURCE_ERRORS as e:
        return str(e) or type(e).__name__
    errors = validate(ev, ev_schema)
    return ", ".join(errors) if errors else None


def isolate_evidence(draft: dict) -> dict:
    """finding마다 evidence를 하나씩 검사해, 쓸 수 없는 출처를 excluded_evidence(사유 포함)로 옮긴다.

    출처 하나의 오류가 보고서 전체를 실패시키지 않게 한다. finding 구조 자체가 틀리면 그대로 두고
    스키마 검사에 맡긴다. 입력은 바꾸지 않는다.
    """
    staged = copy.deepcopy(draft)
    findings = staged.get("findings")
    if not isinstance(findings, list):
        return staged
    schema = load_schema()
    ev_schema = {**schema["$defs"]["evidence"], "$defs": schema["$defs"]}
    for f in findings:
        if not isinstance(f, dict) or not isinstance(f.get("evidence"), list):
            continue
        kept, excluded = [], []
        for ev in f["evidence"]:
            reason = evidence_problem(ev, ev_schema)
            if reason is None:
                kept.append(ev)
            else:
                excluded.append(excluded_entry(ev, reason))
        f["evidence"] = kept
        if excluded:
            previous = f.get("excluded_evidence")
            f["excluded_evidence"] = (previous if isinstance(previous, list) else []) + excluded
    return staged


WITHHOLD_NO_EVENT = (
    "basis가 current_event인데 판정에 쓸 수 있는 evidence가 없다(호스트가 있는 URL, 제목, 관련 설명,"
    " 게시일, 기준 시각 {cutoff} 이전 게시)"
)
WITHHOLD_NO_READING = "basis가 textual_ambiguity인데 alternative_reading이 없다"
WITHHOLD_NO_PROPERTY = "basis가 content_property인데 property가 없다"
WITHHOLD_UNVERIFIED = "원문 무결성을 확인하지 못해 content_property 인용을 대조할 수 없다"
WITHHOLD_QUOTE = (
    "인용(excerpt)이 원문 {start}~{end}행에 없다(공백 차이만 허용, 맞은 원문 구간의 문자·숫자 {min}자 이상,"
    " '*'와 통일 표기는 개인정보 후보 구간에만)"
)
WITHHOLD_NO_PII = "property가 personal_information인데 인용 범위에 개인정보 후보가 없다"
# 자막 파일이 아닌 입력에만 쓴다. 그 입력에서는 시간 위치도 대조하지 않는다(문구는 main과 같다: 텍스트 입력 출력 고정).
WITHHOLD_LOCATION = (
    "위치가 줄(lines)이 아니어서({kind}) content_property 인용을 대조할 수 없다(시간·장면·이미지 위치의 인용 대조는 아직 없다)"
)
# 자막 파일 입력의 장면·이미지 위치. 자막의 시간 구간은 칸 본문과 대조한다(WITHHOLD_CUE_QUOTE).
WITHHOLD_LOCATION_SUBTITLE = (
    "위치가 시간 구간(time_range)이 아니어서({kind}) content_property 인용을 대조할 수 없다(자막 파일은 시간 구간 안의"
    " 칸 본문과만 대조한다. 장면·이미지 위치의 인용 대조는 아직 없다)"
)
WITHHOLD_NO_CUE = (
    "시간 구간 {span} 안에 시작과 끝이 모두 드는 자막 칸이 없다(content_property 인용은 구간 안에 온전히 든 칸의 본문으로"
    " 대조한다)"
)
WITHHOLD_CUE_QUOTE = (
    "인용(excerpt)이 시간 구간 {span} 안의 자막 칸 본문에 없다(구간 안에 온전히 든 칸을 시간 순서로 이어 대조, 공백 차이만"
    " 허용, 맞은 본문 구간의 문자·숫자 {min}자 이상, '*'와 통일 표기는 개인정보 후보 구간에만)"
)
LEVEL_LOWERED = " (근거 finding이 보류되어 단계를 1로 낮췄다)"
# 화면 위치. 글자에 대한 지적과 글자가 아닌 지적(사람, 손동작, 배경)을 아직 구분할 수 없어 모두 화면 지적으로 다룬다:
# 수동 검토 사유를 붙이고 판정 심각도를 UNPROVABLE_SEVERITY_CAP로 제한한다(ADR 0009 결정 3, ADR 0010). 구분은 #46·#49에서 정한다.
SCREEN_LOCATION_KINDS = ("frame", "image_region")
SCREEN_REASON = "other_critical"

# 출력에서 개인정보 가림을 하지 않는 키: 시각·해시 같은 기계 값. URL은 display_url로 따로 가린다.
_NO_MASK_KEYS = {"published_at", "event_date", "retrieved_at", "as_of", "search_before", "publish_at",
                 "analyzed_at", "sha256", "schema_version", "document_sha256", "created_at", "media_sha256"}


def _extract_shape_problem(extracted) -> str | None:
    if not isinstance(extracted, dict) or not extracted:
        return "추출본(--extract)이 비어 있거나 JSON 객체가 아니다"
    if not isinstance(extracted.get("lines"), list) or not isinstance(extracted.get("line_count"), int) \
            or not isinstance(extracted.get("sha256"), str):
        return "추출본(--extract)이 extract_content.py의 출력 형식이 아니다(lines, line_count, sha256)"
    return None


def _candidates_shape_problem(extracted: dict) -> str | None:
    """추출본 pii_candidates 형식(모든 입력). 키가 없으면 문제로 보지 않는다(식별자를 확인할 수 없는 것으로 다룬다)."""
    if "pii_candidates" not in extracted:
        return None
    candidates = extracted["pii_candidates"]
    if not isinstance(candidates, list):
        return "목록이 아니다"
    for item in candidates:
        if not isinstance(item, dict):
            return "항목이 객체가 아니다"
        if not isinstance(item.get("line"), int) or isinstance(item.get("line"), bool):
            return "line이 정수가 아니다"
        if not isinstance(item.get("type"), str):
            return "type이 문자열이 아니다"
    return None


def _lines_shape_problem(extracted: dict) -> str | None:
    """이미지 입력의 추출본 lines 항목 형식(n은 정수, text는 문자열). 원문 없이 줄 글자를 볼 때 쓴다."""
    for item in extracted["lines"]:
        if not isinstance(item, dict):
            return "항목이 객체가 아니다"
        if not isinstance(item.get("n"), int) or isinstance(item.get("n"), bool):
            return "n이 정수가 아니다"
        if not isinstance(item.get("text"), str):
            return "text가 문자열이 아니다"
    return None


def verify_source(draft: dict, extracted: dict | None, raw: bytes | None) -> tuple[str | None, list[str]]:
    """(검증한 원문 텍스트, 오류). 원문 바이트가 없으면 (None, 선언값끼리의 검사 오류)."""
    inp = draft["input"]
    if raw is None:
        if extracted is not None and (extracted["sha256"] != inp["sha256"] or extracted["line_count"] != inp["line_count"]):
            return None, ["추출본(--extract)의 sha256·줄 수가 초안의 input과 다르다. 같은 입력의 extract.json을 넘긴다"]
        return None, []
    try:
        fresh = extract_bytes(raw, inp["path"])
    except UnicodeDecodeError:
        return None, ["원문(--content)을 UTF-8로 읽을 수 없다"]
    except SubtitleError as e:  # 메시지에는 줄 번호와 고정된 설명만 있다
        return None, [f"원문(--content)을 자막({FORMAT_LABELS[subtitle_format(inp['path'])]})으로 읽을 수 없다: {e}"]
    if fresh["sha256"] != inp["sha256"] or fresh["line_count"] != inp["line_count"]:
        return None, ["원문(--content)의 sha256·줄 수가 초안의 input과 다르다. 분석한 그 파일을 넘긴다"]
    if extracted is not None:
        keys = ("sha256", "line_count", "lines", "pii_candidates") + (("cues",) if "cues" in fresh else ())
        for key in keys:
            if extracted.get(key) != fresh[key]:
                where = ""
                if key == "lines" and isinstance(extracted.get("lines"), list):
                    bad = next((i for i, (a, b) in enumerate(zip(extracted["lines"], fresh["lines"]), start=1)
                                if a != b), min(len(extracted["lines"]), len(fresh["lines"])) + 1)
                    where = f"({bad}번째 줄 항목부터)"
                return None, [f"추출본(--extract)의 {key}가 원문(--content)에서 다시 만든 값과 다르다{where}"]
    return raw.decode("utf-8-sig"), []


def mark_extractor_limitation(draft: dict, raw: bytes) -> None:
    """검증한 원문에서 추출기의 한계 문장을 다시 만들어, 글자가 정확히 같은 초안 한계만 도구 문장으로 바꾼다(이슈 #52).

    문장은 extract_content.injection_limitation이 같은 판정과 줄 번호로 만든다. 한 글자라도 다르거나 덧붙인
    한계는 초안의 글로 남아 가려진다. 원문을 검증하지 못한 실행에서는 부르지 않는다(모두 초안의 글로 가린다).
    """
    expected = injection_limitation(extract_bytes(raw, draft["input"]["path"]))
    if expected is not None:
        draft["limitations"] = [ToolText(x) if x == expected else x for x in draft["limitations"]]


def derived_problem(draft: dict) -> str | None:
    """파생 문서의 해시(derived_from.document_sha256)가 기준 문서의 해시와 다르면 그 이유.

    verify_source 뒤에 부른다. 원문을 읽었으면 input.sha256은 원문에서 다시 만든 값과 같고, 읽지 못했으면 추출본과 같은
    선언값이다(그 경우는 LIMIT_SOURCE_UNVERIFIED가 따로 적힌다).
    """
    derived = draft["input"].get("derived_from")
    if derived is not None and derived["document_sha256"] != draft["input"]["sha256"]:
        return ("파생 문서의 해시(input.derived_from.document_sha256)가 기준 문서(input.sha256, 원문 --content)의 해시와"
                " 다르다. 도구가 만든 뒤 바뀐 문서인지 확인하고, 도구가 만든 그 문서를 넘긴다")
    return None


def location_kind(loc: dict) -> str:
    return loc.get("kind", "lines")


def subtitle_rules(draft: dict) -> list[str]:
    """기준 문서가 자막 파일(input.path가 .srt, .vtt)일 때의 규칙(ADR 0011). 원문을 읽지 못해도 경로로 판단한다.

    사람이 쓴 자막만 받는다: input.kind는 subtitle이고 derived_from은 없다. 기계 인식 전사를 자막 형식으로 받는 경로는
    #47에서 정한다(소유자 결정 2(ADR 0009 결정 3의 보충)의 수동 검토 규칙이 아직 없다). 위치는 시간 구간으로 적는다(줄 위치를 받지 않는다).
    """
    inp = draft["input"]
    fmt = subtitle_format(inp["path"])
    if fmt is None:
        return []
    label = FORMAT_LABELS[fmt]
    errors = []
    if inp.get("kind") != "subtitle":
        errors.append(f"기준 문서가 자막 파일({label})이면 input.kind는 subtitle이다. 기계 인식 전사(transcript)를 자막"
                      " 형식으로 받는 경로는 아직 없다(#47)")
    if inp.get("derived_from") is not None:
        errors.append(f"자막 파일({label}) 입력은 사람이 쓴 자막만 받아 input.derived_from을 쓰지 않는다. 도구가 만든"
                      " 자막·전사는 #47에서 다룬다")
    for f in draft["findings"]:
        if location_kind(f["location"]) == "lines":
            errors.append(f"{f['id']}: 자막 파일({label}) 입력의 위치는 시간 구간(time_range)으로 적는다(줄 위치는 쓰지 않는다)")
    return errors


def cue_range_errors(draft: dict, cues: list) -> list[str]:
    """시간 위치가 마지막 자막 칸의 끝을 넘으면 오류(텍스트의 "입력 줄 수를 넘는다"에 해당). 원문을 읽었을 때만 부른다."""
    last = max(c.end_ms for c in cues)
    return [f"{f['id']}: 시간 위치가 마지막 자막 칸의 끝({last}ms, {duration_text(last)})을 넘는다"
            for f in draft["findings"]
            if location_kind(f["location"]) == "time_range" and f["location"]["end_ms"] > last]


def is_image_input(draft: dict) -> bool:
    """기준 문서가 에이전트가 이미지에서 옮겨 적은 문서인가(input.kind image, ADR 0013). 소유자 결정 2의 규칙을 받는다."""
    return draft["input"].get("kind") == "image"


def video_item(draft: dict) -> dict | None:
    """영상 속 QR 코드 확인의 영상 항목(input.media의 kind video이고 sampling이 있는 것, ADR 0018). 없으면 None."""
    if not is_image_input(draft):
        return None
    return next((m for m in draft["input"].get("media", []) if m.get("kind") == "video" and "sampling" in m), None)


def sheet_items(draft: dict) -> list[dict]:
    """영상에서 뽑은 모음 사진 항목(video_sheet가 있는 이미지)."""
    return [m for m in draft["input"].get("media", []) if "video_sheet" in m]


def interval_text(ms: int) -> str:
    """간격 표시(초). 0.2초, 0.5초, 1초."""
    return f"{ms / 1000:g}초"


def sheet_spans(sheets: list[dict]) -> str:
    """모음 사진들의 장면 시각 범위(찍힌 시각 표시). 사진마다 첫 장면~마지막 장면."""
    return ", ".join(f"{stamp_text(m['video_sheet']['times_ms'][0])}~{stamp_text(m['video_sheet']['times_ms'][-1])}"
                     for m in sheets)


def _extract_record(media: list[dict]) -> list[dict]:
    """초안의 미디어에서 추출 단계가 기록하지 않은 키(계산 필드 file_verified, 에이전트가 채우는 qr_check)를 뺀 것."""
    return [{k: v for k, v in m.items() if k not in ("file_verified", "qr_check")} for m in media]


# 추출본 images 항목의 키와 자료형(extract_content.py --image의 출력, narak_image.image_record).
_IMAGE_RECORD_TYPES = {"id": str, "kind": str, "path": str, "sha256": str, "width": int, "height": int, "format": str,
                       "size_bytes": int, "metadata_kinds": list}


def _ints(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, int) and not isinstance(v, bool) for v in value)


def _int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


_SAMPLING_KEYS = ("interval_ms", "frames", "sheets", "first_ms", "last_ms", "max_gap_ms")


def _video_shape_problem(video) -> str | None:
    """추출본 video의 형식 문제(extract_content.py --video-sheets의 출력, narak_video.build_records). 없으면 None."""
    if not isinstance(video, dict):
        return "video가 객체가 아니다"
    if video.get("id") != "M001" or video.get("kind") != "video" or not isinstance(video.get("path"), str) \
            or not isinstance(video.get("sha256"), str) or not _int(video.get("size_bytes")) \
            or not _int(video.get("duration_ms")):
        return "video의 id, kind, path, sha256, size_bytes, duration_ms가 틀렸다"
    sampling = video.get("sampling")
    if not isinstance(sampling, dict) or not all(_int(sampling.get(k)) for k in _SAMPLING_KEYS) \
            or not _ints(sampling.get("missing_sheets")):
        return "video의 sampling이 틀렸다"
    return None


def _images_shape_problem(recorded: list, video: dict | None = None) -> str | None:
    """추출본 images의 형식 문제(인덱싱 전에 본다). 없으면 None. video가 있으면 images는 그 영상의 모음 사진이다."""
    for i, m in enumerate(recorded, start=1):
        if not isinstance(m, dict):
            return f"{i}번째 항목이 객체가 아니다"
        for key, kind in _IMAGE_RECORD_TYPES.items():
            value = m.get(key)
            if not isinstance(value, kind) or isinstance(value, bool):
                return f"{i}번째 항목의 {key}가 없거나 자료형이 틀렸다"
        if m["kind"] != "image" or not all(isinstance(k, str) for k in m["metadata_kinds"]):
            return f"{i}번째 항목의 kind나 metadata_kinds가 틀렸다"
        sheet = m.get("video_sheet")
        if (sheet is None) != (video is None):
            return f"{i}번째 항목의 video_sheet가 추출본의 video와 맞지 않는다"
        if sheet is not None and (not isinstance(sheet, dict) or sheet.get("video_id") != video["id"]
                                  or not _int(sheet.get("number")) or not _ints(sheet.get("times_ms"))
                                  or not sheet["times_ms"] or m["width"] % GRID or m["height"] % GRID):
            return f"{i}번째 항목의 video_sheet가 틀렸다"
    for key in ("id", "path"):
        dupes = duplicates([m[key] for m in recorded])
        if dupes:
            return f"{key}가 중복된다"
    return None


def image_rules(draft: dict, extracted: dict | None, images: dict | None,
                video: dict | None = None) -> tuple[set[str], list[str]]:
    """(--image로 읽어 대조한 이미지 id, 오류). 입력 종류의 구분은 추출 단계가 기록한 것이고 초안이 바꿀 수 없다.

    - 추출본에 images가 있으면(extract_content.py --image) 초안은 input.kind image여야 하고, input.kind가 image인 초안은
      그런 추출본이 있어야 한다. --image는 이미지 입력에만 쓴다. 그래서 이미지 입력을 텍스트로 바꿔 적거나(판정이 올라감)
      텍스트를 이미지 입력으로 바꿔 적은(판정이 낮아짐) 초안은 초안 오류다.
    - 초안의 input.media는 추출본의 images와 같고(file_verified, qr_check 말고) derived_from.media_ids는 그 id 전부다.
    - images는 --image로 넘긴 파일(파일 이름 -> 바이트, 그 바이트로 만든 기록(read_image_records), 읽지 못했으면 None)이다.
      추출본의 같은 이름 항목과 SHA-256, 크기, 형식, 메타데이터 종류를 대조하고 다르면 오류다. 읽지 못한 파일과 넘기지 않은
      파일은 대조하지 않은 것으로 남는다.
    - 추출본 images의 키·자료형·id와 이름의 중복은 인덱싱 전에 본다(틀리면 내부 오류 대신 초안 오류).
    - 영상 속 QR 코드 확인(ADR 0018)이면 추출본의 video가 input.media의 맨 앞(M001)이고 images는 그 모음 사진이다. images는
      --video-sheets 폴더에서 다시 만든 모음 사진 기록이고, video는 그 폴더의 장면 기록(duration_ms, sampling)과 --video로
      다시 잰 영상의 sha256·size_bytes(넘겼을 때만)다. 다르면 오류다.
    """
    images = images or {}
    image_input = is_image_input(draft)
    recorded = extracted.get("images") if isinstance(extracted, dict) else None
    video_rec = extracted.get("video") if isinstance(extracted, dict) else None
    if video is not None and video_rec is None:
        return set(), ["--video-sheets와 --video는 영상 속 QR 코드 확인(extract_content.py --video-sheets)의 초안에만 쓴다"]
    if video_rec is not None and images and video is None:
        return set(), ["영상 모음 사진 입력에는 --image를 쓰지 않는다. 모음 사진 폴더를 --video-sheets로 넘긴다"]
    if images and not image_input:
        return set(), ["--image는 이미지 입력(input.kind image)의 초안에만 쓴다"]
    if recorded is not None and not image_input:
        return set(), ["추출본은 이미지 입력(extract_content.py --image)인데 초안의 input.kind가 image가 아니다. 추출 단계가 기록한"
                       " 입력 종류를 초안에서 바꾸지 않는다"]
    if not image_input:
        return set(), []
    if not isinstance(recorded, list) or not recorded:
        return set(), ["input.kind가 image인 초안은 extract_content.py --image로 만든 추출본(images)이 있어야 한다. 이미지 파일과"
                       " 옮겨 적은 문서로 1단계를 다시 한다"]
    problem = (_video_shape_problem(video_rec) if video_rec is not None else None) or _images_shape_problem(recorded, video_rec)
    if problem:
        return set(), [f"추출본(--extract)의 images가 extract_content.py --image의 출력 형식이 아니다({problem}). 이미지 파일과"
                       " 옮겨 적은 문서로 1단계를 다시 한다"]
    if video_rec is None:
        sheets_as_images = [m["id"] for m in recorded if is_sheet_name(m["path"])]
        if sheets_as_images:  # 0.9 이전 계산기로 만든 추출본도 여기서 거절한다. 파일 이름은 싣지 않는다
            return set(), [f"이미지 {', '.join(sheets_as_images)}의 파일 이름이 영상 모음 사진(qrsheet_번호.jpg, 그 복사본) 형식이다."
                           " 모음 사진은 일반 이미지로 검토하지 않는다. 영상과 모음 사진 폴더를 --video와 --video-sheets로 넘겨"
                           " 1단계부터 다시 한다"]
    errors = []
    media = draft["input"].get("media", [])
    expected = ([video_rec] if video_rec is not None else []) + recorded
    if _extract_record(media) != expected:
        errors.append("초안의 input.media가 추출본의 images와 다르다. 이미지의 id, 파일 이름, 해시, 크기, 형식, 메타데이터 종류는"
                      " 추출 단계가 기록한 값을 그대로 둔다" + ("(영상의 기록과 모음 사진의 장면 시각도 같다)" if video_rec else ""))
    ids = [m.get("id") for m in expected]
    if draft["input"]["derived_from"]["media_ids"] != ids:
        errors.append("이미지 입력의 input.derived_from.media_ids는 추출본(images)의 id 전부를 그 순서대로 적는다")
    verified = set()
    if video_rec is not None and video is not None:
        if video.get("duration_ms") != video_rec["duration_ms"] or video.get("sampling") != video_rec["sampling"]:
            errors.append("모음 사진 폴더(--video-sheets)의 장면 기록(times.txt, duration.txt, 모음 사진 수)이 추출본(video)과"
                          " 다르다. 추출한 뒤 폴더가 바뀌었으면 1단계부터 다시 한다")
        if "sha256" in video:
            if (video["sha256"], video["size_bytes"]) != (video_rec["sha256"], video_rec["size_bytes"]):
                errors.append("영상(--video)의 sha256이 추출본(video)과 다르다. 1단계에서 넘긴 그 영상 파일을 넘긴다")
            else:
                verified.add(video_rec["id"])
    by_name = {m.get("path"): m for m in recorded}
    for name, data in images.items():
        rec = by_name.get(name)
        if rec is None:
            errors.append("모음 사진 폴더(--video-sheets)의 사진이 추출본(images)에 없다. 1단계에서 넘긴 그 폴더를 넘긴다"
                          if video_rec is not None else
                          "--image로 넘긴 이미지가 추출본(images)에 없다. 1단계에서 넘긴 그 이미지 파일들을 넘긴다")
            continue
        if data is None:
            continue
        if isinstance(data, dict):  # CLI가 파일마다 읽어 만든 기록(바이트를 들고 있지 않는다)
            fresh = {**data, "id": rec["id"]} if data else None
        else:
            try:
                fresh = image_record(data, name, rec["id"])
            except ImageError:
                fresh = None
        if fresh is None or fresh["sha256"] != rec.get("sha256"):
            errors.append(f"이미지(--image) {rec['id']}의 sha256이 추출본(images)과 다르다. 추출한 뒤 바뀐 파일이면 1단계부터 다시"
                          " 한다(옮겨 적은 글자와 화면 지적이 달라질 수 있다)")
        elif fresh != rec:
            errors.append(f"이미지(--image) {rec['id']}의 기록(크기, 형식, 메타데이터 종류)이 추출본(images)과 다르다")
        else:
            verified.add(rec["id"])
    return verified, errors


def human_check_rules(draft: dict) -> list[str]:
    """사람이 원본을 확인한 기록(findings[].human_check)의 규칙(ADR 0013). 기록의 진위는 검증하지 못한다.

    이미지 입력의 옮겨 적은 문서 줄 위치에 있는 지적에만 쓰고(근거 유형은 묻지 않는다), 가리키는 이미지(media_id)가
    input.media의 이미지이며 media_sha256이 그 이미지의 해시와 같아야 한다(확인한 대상이 그 입력 파일임을 남긴다).
    checked_by는 보이는 글자가 있어야 한다. 인용 범위에 확정 식별자가 없는 지적의 기록은 원문 대조 뒤 run이 거절한다
    (machine["unused"]). 그 줄의 글자가 가리킨 이미지에 있는지는 대조하지 못한다.
    """
    errors = []
    by_id = {m["id"]: m for m in draft["input"].get("media", [])}
    for f in draft["findings"]:
        check = f.get("human_check")
        if check is None:
            continue
        fid = f["id"]
        if not is_image_input(draft):
            errors.append(f"{fid}: human_check는 이미지 입력(input.kind image)의 지적에만 쓴다")
            continue
        if location_kind(f["location"]) != "lines":
            errors.append(f"{fid}: human_check는 옮겨 적은 문서의 줄 위치에 있고 인용 범위에 확정 식별자가 든 지적에만 쓴다"
                          "(화면 지적은 사람이 확인해도 공개 보류를 만들지 않는다)")
            continue
        if not has_visible_text(check["checked_by"]):
            errors.append(f"{fid}: human_check의 checked_by에 보이는 글자가 없다. 확인한 사람을 적는다")
        image = by_id.get(check["media_id"])
        if image is None or image["kind"] != "image":
            errors.append(f"{fid}: human_check의 media_id {check['media_id']}가 input.media의 이미지가 아니다")
        elif check["media_sha256"] != image["sha256"]:
            errors.append(f"{fid}: human_check의 media_sha256이 {image['id']}의 해시와 다르다(다른 파일을 확인한 기록이다)")
    return errors


def qr_rules(draft: dict) -> list[str]:
    """이미지마다의 QR 코드 확인(input.media[].qr_check)의 규칙(ADR 0017). 실제로 봤는지, QR이 맞는지는 확인하지 못한다.

    이미지 입력에만 쓴다. found이면 그 이미지의 화면 지적(image_region)을 하나 이상 가리키고, 지적의 근거는 property가 있는
    content_property다(근거 부족으로 빠지지 않아 찾은 QR이 보고서에서 사라지지 않는다). 다른 결과이면 지적을 가리키지 않는다.
    """
    errors = []
    by_id = {f["id"]: f for f in draft["findings"]}
    sheets = {m["id"]: m for m in sheet_items(draft)} if video_item(draft) is not None else {}
    for m in draft["input"].get("media", []):
        check = m.get("qr_check")
        if check is None or (m["kind"] == "video" and m is video_item(draft)):
            continue  # 영상의 qr_check는 계산 필드다(run이 초안 값을 지운다)
        where, ids = f"input.media {m['id']}의 qr_check", check["finding_ids"]
        if not is_image_input(draft):
            errors.append(f"{where}: 이미지 입력(input.kind image)에만 쓴다")
            continue
        if check["result"] != "found":
            if ids:
                errors.append(f"{where}: result가 {check['result']}이면 finding_ids는 빈 목록이다. QR 코드를 찾았으면 result를"
                              " found로 적는다")
            continue
        if not ids:
            errors.append(f"{where}: result가 found이면 찾은 QR 코드마다 화면 지적을 쓰고 그 ID를 finding_ids에 적는다")
        if duplicates(ids):
            errors.append(f"{where}: finding_ids가 중복된다")
        for i, fid in enumerate(ids):
            f = by_id.get(fid)
            if f is None:  # 넣은 값은 적지 않는다. 스캔한 내용일 수 있다
                errors.append(f"{where}: finding_ids[{i}]가 없는 finding을 가리킨다")
            elif location_kind(f["location"]) != "image_region" or not (
                    f["location"]["image_id"] == m["id"] or (m["id"] in sheets and _sheet_overlap(f, m, sheets))):
                errors.append(f"{where}: {fid}의 위치가 이 이미지의 영역(image_region)이 아니다"
                              + ("(다른 모음 사진의 지적이면 그 시각 구간이 이 사진의 장면과 겹쳐야 한다)" if m["id"] in sheets else ""))
            elif f["basis"]["type"] != "content_property" or not f["basis"].get("property"):
                errors.append(f"{where}: QR 코드 지적 {fid}의 근거는 property를 적은 content_property다")
            elif f["basis"]["property"] == "third_party_work":
                # low 저작물 지적은 수동 검토 사유가 없어, QR 코드 지적으로 쓰면 스캔하라는 수동 검토가 사라진다(ADR 0017, 0019).
                errors.append(f"{where}: QR 코드 지적 {fid}의 property는 third_party_work가 아니다. QR 코드는"
                              " personal_information이나 other로 적는다(risk-taxonomy.md의 QR 코드 절)")
    # 영상은 QR 코드만 보는 입력이라 모음 사진을 가리키는 화면 지적은 모두 QR 코드 지적이다. 지적에서 출발해, 그 지적이 보인
    # 시각 구간에 장면이 든 모음 사진은 모두 그 지적을 적게 한다(사진마다의 결과를 모두 none_seen으로 두고 지적만 남겨
    # 영상 요약이 "찾지 못함"이 되지 않게, 보고서의 장면별 결과가 서로 맞게).
    for f in draft["findings"]:
        fid = f["id"]
        if location_kind(f["location"]) != "image_region" or f["location"]["image_id"] not in sheets:
            continue
        for m in sheets.values():
            check = m.get("qr_check") or {"result": "not_checked", "finding_ids": []}
            if _sheet_overlap(f, m, sheets) and fid not in check["finding_ids"]:
                errors.append(f"input.media {m['id']}의 qr_check: QR 코드 지적 {fid}가 보인 시각 구간에 이 모음 사진의 장면이 있다."
                              " result를 found로 적고 finding_ids에 그 지적을 넣는다")
    return errors


def copyright_rules(draft: dict) -> list[str]:
    """남의 저작물 확인(copyright_check)의 규칙(ADR 0019). 실제로 봤는지와 남의 저작물이 맞는지는 확인하지 못한다.

    finding_ids는 property가 third_party_work인 지적 전부다(빠뜨리거나 다른 지적을 넣으면 오류). found이면 하나 이상,
    none_seen이면 빈 목록이다. not_checked는 다 보기 전에 찾은 지적을 함께 적을 수 있다. 칸이 없으면 보지 않는다.
    """
    check = draft.get("copyright_check")
    if check is None:
        return []
    where, ids = "copyright_check", check["finding_ids"]
    errors = []
    if duplicates(ids):
        errors.append(f"{where}: finding_ids가 중복된다")
    by_id = {f["id"]: f for f in draft["findings"]}
    marked = [f["id"] for f in draft["findings"]
              if f["basis"]["type"] == "content_property" and f["basis"].get("property") == "third_party_work"]
    for fid in ids:
        f = by_id.get(fid)
        if f is None:
            errors.append(f"{where}: 없는 finding {fid}를 가리킨다")
        elif fid not in marked:
            errors.append(f"{where}: {fid}의 근거가 property third_party_work인 content_property가 아니다")
    missing = [fid for fid in marked if fid not in ids]
    if missing:
        errors.append(f"{where}: 남의 저작물 지적({', '.join(missing)})을 finding_ids에 넣는다")
    if check["result"] == "found" and not ids:
        errors.append(f"{where}: result가 found이면 남의 저작물마다 지적을 쓰고 그 ID를 finding_ids에 적는다")
    if check["result"] == "none_seen" and ids:
        errors.append(f"{where}: result가 none_seen이면 finding_ids는 빈 목록이다. 남의 저작물을 찾았으면 found로 적는다")
    mr = draft["manual_review"]
    drafted = [x["reason"] for x in mr["sources"] if x["source"] == "draft"] if "sources" in mr else mr["reasons"]
    if check["result"] == "none_seen" and "third_party_work" in drafted:
        errors.append(f"{where}: result가 none_seen인데 초안의 manual_review.reasons에 third_party_work가 있다. 남의 저작물을"
                      " 찾았으면 지적을 쓰고 found로 적고, 찾지 못했으면 그 사유를 지운다")
    return errors


def _sheet_overlap(f: dict, m: dict, sheets: dict) -> bool:
    """모음 사진 지적 f의 시각 구간(start_ms~end_ms)이 모음 사진 m의 장면 시각과 겹치는가."""
    loc = f["location"]
    if loc.get("image_id") not in sheets or "start_ms" not in loc or "end_ms" not in loc:
        return False
    return any(loc["start_ms"] - 1 <= t <= loc["end_ms"] + 1 for t in m["video_sheet"]["times_ms"])


def _region_problem(where: str, region: dict, image: dict) -> str | None:
    if region["x"] + region["width"] > image["width"] or region["y"] + region["height"] > image["height"]:
        return f"{where}: 영역(region)이 이미지 {image['id']}의 크기({image['width']}x{image['height']}) 밖으로 나간다"
    return None


def media_rules(draft: dict) -> list[str]:
    """입력 종류·미디어·검토 범위·미디어 위치의 형식 밖 규칙(ADR 0010). 스키마가 확인하지 못하는 범위와 참조를 본다."""
    errors = []
    inp = draft["input"]
    media = inp.get("media", [])
    dupes = duplicates([m["id"] for m in media])
    if dupes:
        errors.append(f"input.media의 id가 중복된다: {dupes}")
    by_id = {m["id"]: m for m in media}
    coverage = draft.get("coverage")
    duration = coverage.get("duration_ms") if coverage else None
    video = video_item(draft)
    if video is not None and coverage is not None:
        errors.append("영상 모음 사진 입력에는 coverage를 쓰지 않는다. 띄엄띄엄 뽑은 장면을 본 구간으로 적지 않고, 검토한 장면은"
                      " 계산 단계가 장면 기록(input.media의 sampling)으로 적는다")
    sampled = sorted(t for m in sheet_items(draft) for t in m["video_sheet"]["times_ms"]) if video is not None else []

    derived = inp.get("derived_from")
    if derived is not None:
        dupes = duplicates(derived["media_ids"])
        if dupes:
            errors.append(f"input.derived_from.media_ids가 중복된다: {dupes}")
        for mid in derived["media_ids"]:
            if mid not in by_id:
                errors.append(f"input.derived_from: 없는 미디어 {mid}를 가리킨다(input.media)")
    for m in media:
        if "source_id" in m:
            src = by_id.get(m["source_id"])
            if src is None or src["kind"] != "video":
                errors.append(f"input.media {m['id']}: source_id {m['source_id']}가 input.media의 영상(video)이 아니다")
            if duration is not None and m["at_ms"] >= duration:
                errors.append(f"input.media {m['id']}: at_ms가 전체 길이(coverage.duration_ms) 이상이다")

    if coverage is not None:
        for i, r in enumerate(coverage.get("reviewed_ranges", []), start=1):
            if r["end_ms"] <= r["start_ms"]:
                errors.append(f"coverage.reviewed_ranges {i}번째: end_ms가 start_ms보다 크지 않다")
            elif r["end_ms"] > duration:
                errors.append(f"coverage.reviewed_ranges {i}번째: end_ms가 전체 길이(coverage.duration_ms)를 넘는다")
        if "scenes_total" in coverage and coverage["scenes_reviewed"] > coverage["scenes_total"]:
            errors.append("coverage: scenes_reviewed가 scenes_total보다 크다")

    for f in draft["findings"]:
        loc, fid = f["location"], f["id"]
        kind = location_kind(loc)
        if kind == "time_range":
            if inp.get("kind") not in ("subtitle", "transcript"):
                errors.append(f"{fid}: 시간 위치(time_range)는 input.kind가 subtitle이나 transcript일 때만 쓴다")
            if loc["end_ms"] <= loc["start_ms"]:
                errors.append(f"{fid}: end_ms가 start_ms보다 크지 않다")
            elif duration is not None and loc["end_ms"] > duration:
                errors.append(f"{fid}: 시간 위치가 전체 길이(coverage.duration_ms)를 넘는다")
        elif kind in ("frame", "image_region"):
            image = by_id.get(loc["image_id"])
            if image is None or image["kind"] != "image":
                errors.append(f"{fid}: image_id {loc['image_id']}가 input.media의 이미지가 아니다")
                continue
            if kind == "frame" and "at_ms" not in image:
                errors.append(f"{fid}: 장면(frame) 위치의 이미지 {image['id']}에 source_id와 at_ms가 없다")
            if "region" in loc:
                problem = _region_problem(fid, loc["region"], image)
                if problem:
                    errors.append(problem)
                elif kind == "image_region" and "video_sheet" in image and video is not None:
                    errors += _sheet_time_errors(fid, loc, image, sampled)
            if ("start_ms" in loc or "end_ms" in loc) and not ("video_sheet" in image and video is not None):
                errors.append(f"{fid}: start_ms와 end_ms는 영상 모음 사진의 영역(image_region)에만 쓴다")
    return errors


def _near(t: int, sampled: list[int]) -> bool:
    """t가 뽑은 장면 시각 중 하나인가(찍힌 시각의 표시와 기록의 반올림 차이 1ms까지)."""
    i = bisect.bisect_left(sampled, t - 1)
    return i < len(sampled) and sampled[i] <= t + 1


def _sheet_time_errors(fid: str, loc: dict, image: dict, sampled: list[int]) -> list[str]:
    """모음 사진 영역 지적의 시각 규칙(ADR 0018). 시각은 사진에 찍힌 값이고 장면 번호로 계산하지 않는다.

    start_ms와 end_ms(QR 코드가 보인 첫·마지막 장면의 찍힌 시각)가 모두 있어야 하고, 둘 다 뽑은 장면의 시각이며, 영역의
    가운데가 든 칸의 장면 시각이 그 구간 안에 있어야 한다. 넣은 값은 오류 문구에 싣지 않는다.
    """
    if "start_ms" not in loc or "end_ms" not in loc:
        return [f"{fid}: 모음 사진의 영역에는 QR 코드가 보인 첫 장면과 마지막 장면의 시각(start_ms, end_ms)을 사진에 찍힌 값으로"
                " 적는다"]
    if loc["end_ms"] < loc["start_ms"]:
        return [f"{fid}: end_ms가 start_ms보다 작다"]
    if not (_near(loc["start_ms"], sampled) and _near(loc["end_ms"], sampled)):
        return [f"{fid}: start_ms나 end_ms가 모음 사진에 찍힌 장면 시각이 아니다. 장면 번호로 계산하지 말고 칸 위에 찍힌 시각을"
                " 밀리초로 적는다"]
    region, times = loc["region"], image["video_sheet"]["times_ms"]
    col = (region["x"] + region["width"] // 2) * GRID // image["width"]
    row = (region["y"] + region["height"] // 2) * GRID // image["height"]
    cell = row * GRID + col
    if cell >= len(times):
        return [f"{fid}: 영역의 가운데가 모음 사진의 빈 칸에 있다"]
    if not loc["start_ms"] - 1 <= times[cell] <= loc["end_ms"] + 1:
        return [f"{fid}: 영역이 있는 칸의 장면 시각({stamp_text(times[cell])})이 start_ms~end_ms 밖이다. 영역은 QR 코드가 보인"
                " 칸 하나에 그린다"]
    return []


def check_rules(draft: dict) -> list[str]:
    """초안 전체를 무효로 만드는 구조 규칙. 빈 목록이면 통과. finding 하나의 근거 부족은 withhold가 다룬다."""
    errors = []
    findings = draft["findings"]
    ids = [f["id"] for f in findings]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        errors.append(f"finding id가 중복된다: {dupes}")
    known = set(ids)
    line_count = draft["input"]["line_count"]

    try:
        judgment_cutoff(draft)
    except ValueError as e:
        return [str(e)]
    for f in findings:
        loc = f["location"]
        if location_kind(loc) != "lines":
            continue  # media_rules가 본다
        if loc["line_end"] < loc["line_start"]:
            errors.append(f"{f['id']}: line_end가 line_start보다 작다")
        if loc["line_end"] > line_count:
            errors.append(f"{f['id']}: 위치가 입력 줄 수({line_count})를 넘는다")

    def check_refs(where: str, refs: list[str]) -> None:
        for r in refs:
            if r not in known:
                errors.append(f"{where}: 없는 finding {r}를 가리킨다")

    for key, d in draft["dimensions"].items():
        check_refs(f"dimensions.{key}", d["finding_ids"])
        if d["level"] is not None and d["level"] >= 2 and not d["finding_ids"]:
            errors.append(
                f"dimensions.{key}: level {d['level']}이면 근거 finding_ids가 하나 이상 있어야 한다"
            )
    for p in draft["perspectives"]:
        check_refs(f"perspectives.{p['persona']}", p.get("finding_ids", []))
    check_refs("timing", draft["timing"]["related_finding_ids"])
    return (errors + media_rules(draft) + subtitle_rules(draft) + human_check_rules(draft) + qr_rules(draft)
            + copyright_rules(draft))


def reason_sources(draft: dict) -> list[dict]:
    """manual_review 사유와 그 출처. 초안이 쓴 사유는 "draft", content_property finding과 화면 위치 finding의 자동 사유는
    그 finding ID. 추출본의 확정 식별자 사유("extract")는 run이 마지막에 add_identifier_source로 더한다.

    자동 사유는 finding이 보류되더라도 남긴다(사람이 봐야 하므로). 다만 critical 검사는 사유의 출처를 본다.
    """
    sources = [{"reason": r, "source": "draft"} for r in draft["manual_review"]["reasons"]]
    for f in draft["findings"]:
        prop = f["basis"].get("property") if f["basis"]["type"] == "content_property" else None
        if prop:
            # 출처 한 줄로 끝나는 남의 저작물 지적(low)은 화면 지적이어도 사유를 받지 않는다(ADR 0019, 이슈 #20의 1번).
            if not low_without_reason(f):
                sources.append({"reason": CONTENT_PROPERTY_REASON[prop], "source": f["id"]})
        elif location_kind(f["location"]) in SCREEN_LOCATION_KINDS:
            # 화면 지적은 근거 유형과 관계없이 사람이 본다. content_property는 위의 자동 사유가 이미 그 finding에 묶인다.
            sources.append({"reason": SCREEN_REASON, "source": f["id"]})
    if is_image_input(draft):
        # 이미지 메타데이터는 스크립트가 찾은 사실이라 초안의 사유와 관계없이 사람이 본다. 출처는 그 이미지의 id다(ADR 0013).
        for m in draft["input"].get("media", []):
            if m.get("metadata_kinds"):
                sources.append({"reason": "personal_information", "source": m["id"]})
    unique = {(s["reason"], s["source"]): s for s in sources}
    return list(unique.values())


def low_without_reason(f: dict) -> bool:
    """심각도 low라 자동 사유를 받지 않는 content_property 지적인가(LOW_SEVERITY_NO_REASON_PROPERTIES, ADR 0019)."""
    return (f["basis"]["type"] == "content_property" and f["basis"].get("property") in LOW_SEVERITY_NO_REASON_PROPERTIES
            and f["severity"] == "low")


# 추출본이 확정한 식별자의 수동 검토 사유 출처(이슈 #65). 초안이 사유를 비워도 남는다.
IDENTIFIER_SOURCE = "extract"


def confirmed_identifiers(extracted: dict | None, raw: bytes | None, path: str) -> bool:
    """추출기가 확정한 식별자(IDENTIFIER_KINDS)가 입력에 있는가. 이름 후보는 가림 전용이라 세지 않는다.

    추출본(--extract)의 pii_candidates를 본다. 원문을 함께 읽었으면 verify_source가 둘이 같은 것을 이미 확인했다. 추출본 없이
    (라이브러리 호출) 원문만 있으면 원문에서 다시 만든다. 후보의 형식은 run이 먼저 확인한다(_candidates_shape_problem).
    """
    if isinstance(extracted, dict):
        candidates = extracted.get("pii_candidates")
    elif raw is not None:
        candidates = extract_bytes(raw, path)["pii_candidates"]
    else:
        candidates = None
    return isinstance(candidates, list) and any(
        isinstance(c, dict) and c.get("type") in IDENTIFIER_KINDS for c in candidates)


def add_identifier_source(manual_review: dict) -> None:
    """확정 식별자의 personal_information 사유를 넣는다. 초안·지적·이미지 메타데이터가 이미 그 사유를 냈으면 더하지 않는다.

    추출기가 확정한 위험 신호는 초안이 무엇을 쓰든 약해지지 않는다. 초안은 사유를 더할 수만 있다(이슈 #65).
    """
    sources = manual_review["sources"]
    if any(s["reason"] == "personal_information" for s in sources):
        return
    sources.append({"reason": "personal_information", "source": IDENTIFIER_SOURCE})
    manual_review["reasons"] = list(dict.fromkeys(s["reason"] for s in sources))


def critical_reason_errors(findings: list[dict], sources: list[dict]) -> list[str]:
    """critical finding마다 그 finding에 묶인 사유(초안 사유 또는 그 finding의 자동 사유)가 있어야 한다."""
    return [CRITICAL_NO_REASON.format(id=f["id"]) for f in findings
            if f["severity"] == "critical" and not any(s["source"] in ("draft", f["id"]) for s in sources)]


def withhold_reasons(f: dict, draft: dict, cutoff: datetime, source_text: str | None,
                     cues: list | None = None, names: tuple[str, ...] = ()) -> tuple[list[str], bool]:
    """(finding 하나를 판정에 쓸 수 없는 이유, 코드가 입증했는지). 이유가 빈 목록이면 쓸 수 있다.

    입증은 personal_information 인용 범위에 확정 식별자(IDENTIFIER_KINDS)가 있을 때뿐이다. 이름 후보만
    있으면 쓸 수는 있지만 입증하지 못한 것으로 본다(가림 전용). content_property면 인용을 가린 값으로 바꾼다.
    cues는 검증한 원문이 자막 파일일 때의 칸 목록이다. 시간 위치의 인용은 구간 안에 온전히 든 칸의 본문(태그를 뺀 것)을
    시간 순서로 이어 대조한다(ADR 0011). 개인정보 후보 구간은 추출본의 가림과 같은 구간이다(자막은 cue_quote_text, 텍스트는
    quote_spans). names는 원문에서 찾은 이름이고, 이름 치환 뒤에 새로 찾은 후보의 구간을 정하는 데 쓴다(ADR 0012).
    """
    basis = f["basis"]
    if basis["type"] == "current_event":
        if not any(ineffective_reason(ev, cutoff, draft) is None for ev in f["evidence"]):
            return [WITHHOLD_NO_EVENT.format(cutoff=iso(cutoff))], False
        return [], False
    if basis["type"] == "textual_ambiguity":
        return ([], False) if basis.get("alternative_reading", "").strip() else ([WITHHOLD_NO_READING], False)
    # content_property
    if not basis.get("property"):
        return [WITHHOLD_NO_PROPERTY], False
    if is_image_input(draft) and location_kind(f["location"]) == "image_region":
        # 이미지 입력의 화면 지적(사람, 상징, 손동작, 배경 등 글자가 아닌 것): 대조할 글자가 없어 인용을 대조하지 않고 판정에
        # 남긴다. 입증하지 못한 것으로 보아 판정 심각도가 high를 넘지 않고, 그 property의 수동 검토 사유가 붙는다(ADR 0013).
        return [], False
    if source_text is None:
        return [WITHHOLD_UNVERIFIED], False
    loc = f["location"]
    if location_kind(loc) == "time_range" and cues is not None:
        span = span_text(loc["start_ms"], loc["end_ms"])
        inside = cues_in_range(cues, loc["start_ms"], loc["end_ms"])
        if not inside:
            return [WITHHOLD_NO_CUE.format(span=span)], False
        match = match_quote(f["excerpt"], *cue_quote_text(inside, names))
        if match is None:
            return [WITHHOLD_CUE_QUOTE.format(span=span, min=MIN_QUOTE_CHARS)], False
    elif location_kind(loc) != "lines":
        message = WITHHOLD_LOCATION if cues is None else WITHHOLD_LOCATION_SUBTITLE
        return [message.format(kind=location_kind(loc))], False
    else:
        lines = source_text.splitlines()[loc["line_start"] - 1 : loc["line_end"]]
        quoted = "\n".join(lines)
        match = match_quote(f["excerpt"], quoted, quote_spans(quoted, names))
        if match is None:
            return [WITHHOLD_QUOTE.format(start=loc["line_start"], end=loc["line_end"], min=MIN_QUOTE_CHARS)], False
    if basis["property"] == "personal_information" and not match.spans:
        return [WITHHOLD_NO_PII], False
    f["excerpt"] = match.masked
    proven = basis["property"] == "personal_information" and any(s.kind in IDENTIFIER_KINDS for s in match.spans)
    return [], proven


def excerpt_has_identifier(excerpt) -> bool:
    """인용 글자 자체에 확정 식별자나 그 통일 표기([전화번호], [이메일], [주민등록번호])가 있는가."""
    if not isinstance(excerpt, str):
        return False
    if any(PLACEHOLDERS[k] in excerpt for k in IDENTIFIER_KINDS):
        return True
    return any(s.kind in IDENTIFIER_KINDS for s in quote_spans(excerpt))


def _extract_line_identifier(f: dict, extract: dict | None) -> bool:
    """원문 없이 추출본으로 지적의 확정 식별자를 본다. 확인할 수 없으면 있는 것으로 본다(ADR 0013 6절).

    위치한 줄 범위의 확정 식별자 후보와, 그 줄 글자에 남은 식별자 통일 표기만 본다. 인용이 그 줄과 그대로 맞는지는
    loose_quote가 따로 본다.
    """
    loc = f["location"]
    start, end = loc["line_start"], loc["line_end"]
    candidates = extract.get("pii_candidates") if isinstance(extract, dict) else None
    if not isinstance(candidates, list):
        return True  # 후보 정보가 없다: 식별자가 없다고 확인하지 못했다
    if any(isinstance(c, dict) and isinstance(c.get("line"), int) and start <= c["line"] <= end
           and c.get("type") in IDENTIFIER_KINDS for c in candidates):
        return True
    texts = {ln["n"]: ln["text"] for ln in extract.get("lines", [])}  # 형식은 run이 먼저 확인한다(_lines_shape_problem)
    for n in range(start, end + 1):
        text = texts.get(n)
        if not isinstance(text, str) or any(PLACEHOLDERS[k] in text for k in IDENTIFIER_KINDS):
            return True  # 줄 글자가 없거나 가린 자리가 남아 있다
    return False


# 원문 없이 인용에 있으면 그대로 맞았다고 보지 않는 가림 표시(별표와 흔히 쓰는 가림 기호).
MASK_MARKS = frozenset("*＊●○■□")


def _flat(text: str) -> str:
    return " ".join(text.split())


def _occurrences(text: str, needle: str) -> int:
    count, at = 0, 0
    while (at := text.find(needle, at)) >= 0:
        count, at = count + 1, at + 1
    return count


def loose_quote(f: dict, extract: dict | None) -> bool:
    """원문 없이, 인용이 지정한 줄의 추출본 글자와 그대로 맞는 독립 인용이라고 확인하지 못하는가(ADR 0013 6절).

    다음 가운데 하나라도 맞으면 그렇다: 인용에 가림 표시(MASK_MARKS)가 있다, 지정한 줄 범위의 추출본 글자와 그대로 맞지
    않는다(공백 차이만 무시하고, 통일 표기는 `[이름]`처럼 토큰 그대로 인용해야 맞는다), 그 범위 밖에도 맞는다(다른 줄에
    식별자 후보가 있는지는 따지지 않는다). 별표 대조나 위치 추측은 하지 않는다.
    """
    excerpt = f["excerpt"]
    if not isinstance(excerpt, str) or any(ch in MASK_MARKS for ch in excerpt):
        return True
    needle = _flat(excerpt)
    lines = extract.get("lines") if isinstance(extract, dict) else None
    if not needle or not isinstance(lines, list):
        return True
    texts = {ln["n"]: ln["text"] for ln in lines}
    loc = f["location"]
    span = range(loc["line_start"], loc["line_end"] + 1)
    if any(not isinstance(texts.get(n), str) for n in span):
        return True
    inside = _occurrences(_flat(" ".join(texts[n] for n in span)), needle)
    if inside == 0:
        return True
    return _occurrences(_flat(" ".join(texts[n] for n in sorted(texts))), needle) > inside


def quote_has_identifier(f: dict, source_text: str | None, names: tuple[str, ...] = (),
                         extract: dict | None = None) -> tuple[bool, bool, str | None]:
    """줄 위치 지적에 확정 식별자(IDENTIFIER_KINDS)가 있는 것으로 보는가, 맞은 인용 범위 밖의 대체 검사로 정했는가, 식별자에
    맞은 인용을 가린 글(없으면 None).

    이미지 입력의 기계 인식 판정(ADR 0013 6절)이다. 식별자가 없다고 확인한 때만 (False, False)이고, 확인하지 못하면 있는
    것으로 본다. content_property가 입증(proven)을 정할 때와 같은 탐지(quote_spans와 인용 대조)를 쓴다.
    - 인용이 지정한 줄에서 맞는 자리 가운데 하나라도 확정 식별자를 포함하면 있다(첫 일치만 보지 않는다).
    - 지정한 줄에서 맞지 않으면 같은 대조 규칙으로 문서 전체를 보고, 확정 식별자에 맞는 자리가 있으면 있다(위치가 어긋난
      별표 가림·띄어 쓴 번호의 인용, 대체 검사). 그 인용은 맞은 자리의 가림으로 바꿔 내보낸다.
    - 그렇지 않아도 인용 글자 자체에 확정 식별자나 그 통일 표기가 있으면 있다(대체 검사).
    - 인용이 어디에도 맞지 않으면 위치한 줄 전체를 본다(대체 검사). 지정한 줄에서 맞았고 식별자가 없으면 없다.
    - 원문을 읽지 못했으면 추출본의 후보와 줄 글자를 본다(대체 검사, _extract_line_identifier).
    """
    loc = f["location"]
    if location_kind(loc) != "lines":
        return False, False, None
    in_excerpt = excerpt_has_identifier(f["excerpt"])
    if source_text is None:
        return (True, True, None) if in_excerpt or _extract_line_identifier(f, extract) else (False, False, None)
    quoted = "\n".join(source_text.splitlines()[loc["line_start"] - 1 : loc["line_end"]])
    spans = quote_spans(quoted, names)
    matches = list(iter_quote_matches(f["excerpt"], quoted, spans))
    hit = next((m for m in matches if any(s.kind in IDENTIFIER_KINDS for s in m.spans)), None)
    if hit is not None:
        return True, False, hit.masked
    if not matches:
        doc = next((m for m in iter_quote_matches(f["excerpt"], source_text, quote_spans(source_text, names))
                    if any(s.kind in IDENTIFIER_KINDS for s in m.spans)), None)
        if doc is not None:
            return True, True, doc.masked
    if in_excerpt:
        return True, True, None
    if matches:
        return False, False, None
    found = any(s.kind in IDENTIFIER_KINDS for s in spans)
    return found, found, None


def _capped(severity: str) -> str:
    cap = SEVERITY_ORDER.index(UNPROVABLE_SEVERITY_CAP)
    return SEVERITY_ORDER[min(SEVERITY_ORDER.index(severity), cap)]


def withhold(draft: dict, source_text: str | None, cues: list | None = None, names: tuple[str, ...] = (),
             machine: dict | None = None, extract: dict | None = None) -> list[dict]:
    """근거가 부족한 finding을 판정에서 빼 withheld 목록으로 돌려준다. draft를 고쳐 쓴다(참조 정리 포함).

    남는 finding에는 판정 심각도(judged_severity)를 적는다. cues는 검증한 자막 원문의 칸 목록이다(withhold_reasons).
    이미지 입력(기계 인식 글자, machine이 있을 때)이면 옮겨 적은 문서의 줄 위치 지적 가운데 인용 범위에 확정 식별자가 든
    지적(quote_has_identifier)은 근거 유형과 관계없이 human_check가 없으면 입증하지 않은 것으로 보고 판정 심각도를 high로
    제한한다(소유자 결정 2). 그 ID는 machine["unconfirmed"]에, human_check가 있는 것은 machine["confirmed"]에 적는다
    (그 지적은 텍스트 입력과 같이 판정한다). 확정 식별자가 없다고 확인한 지적에 human_check가 있으면 근거 부족으로 빠지는
    지적이어도 machine["unused"]다. 대체 검사로 정한 판정 지적은 machine["fallback"]에도 적는다. 원문 없이 인용이 지정한 줄과 그대로 맞는 독립 인용이 아닌
    지적(loose_quote)도 같게 제한하고 machine["loose"]에 적는다. extract는 원문을 읽지
    못했을 때 쓰는 추출본(개인정보 후보와 줄 글자)이다.
    """
    cutoff = judgment_cutoff(draft)
    kept, withheld = [], []
    for f in draft["findings"]:
        reasons, proven = withhold_reasons(f, draft, cutoff, source_text, cues, names)
        unconfirmed = False
        if machine is not None and location_kind(f["location"]) == "lines":
            if proven and not reasons:
                has, fallback, masked = True, False, None
            else:
                has, fallback, masked = quote_has_identifier(f, source_text, names, extract)
            loose = not has and source_text is None and loose_quote(f, extract)
            if loose:
                has = True  # 원문 없이 그대로 맞는 독립 인용이 아니면 식별자를 확인하지 못한 것과 같다(상한 high)
            if masked is not None:
                f["excerpt"] = masked  # 식별자에 맞은 인용은 그 자리의 가림으로 내보낸다(띄어 쓴 번호 등)
            if not has:
                if f.get("human_check") is not None:  # 근거 부족으로 빠지는 지적도 기록 검사는 한다
                    machine["unused"].append(f["id"])
            elif not reasons:
                if f.get("human_check") is not None:
                    machine["confirmed"].append(f["id"])
                else:
                    proven, unconfirmed = False, True
                    machine["unconfirmed"].append(f["id"])
                if fallback:
                    machine["fallback"].append(f["id"])
                if loose:
                    machine["loose"].append(f["id"])
        if reasons:
            withheld.append({k: f[k] for k in ("id", "category", "severity", "location")} | {"reasons": reasons})
        else:
            severity = judged_severity(f, proven)
            f["judged_severity"] = _capped(severity) if unconfirmed else severity
            kept.append(f)
    draft["findings"] = kept
    gone = {w["id"] for w in withheld}
    if gone:
        for d in draft["dimensions"].values():
            before = d["finding_ids"]
            d["finding_ids"] = [i for i in before if i not in gone]
            if before and not d["finding_ids"] and d["level"] is not None and d["level"] >= 2:
                d["level"] = 1
                d["rationale"] = d["rationale"] + LEVEL_LOWERED
        for p in draft["perspectives"]:
            if "finding_ids" in p:
                p["finding_ids"] = [i for i in p["finding_ids"] if i not in gone]
        timing = draft["timing"]
        related = timing["related_finding_ids"]
        timing["related_finding_ids"] = [i for i in related if i not in gone]
        if related and not timing["related_finding_ids"] and timing["suggestion"]:
            timing["suggestion"] = None
            draft["limitations"] = [*draft.get("limitations", []), LIMIT_SUGGESTION_WITHHELD]
    return withheld


def judged_severity(f: dict, proven: bool = False) -> str:
    """판정에 쓰는 심각도. 코드가 입증하지 못한 content_property(proven=False)와 화면 위치의 지적은 high를 넘지 않는다."""
    if (f["basis"]["type"] == "content_property" and not proven) or location_kind(f["location"]) in SCREEN_LOCATION_KINDS:
        return _capped(f["severity"])
    return f["severity"]


def compute(draft: dict, check_text: str | None = None, names: tuple[str, ...] = (), *,
            source_verified: bool = False, images_verified: set | None = None, machine: dict | None = None,
            legacy: bool = False, copyright_legacy: bool = False) -> dict:
    """초안을 받아 계산 필드를 채운 보고서를 돌려준다. 입력은 바꾸지 않는다.

    check_text가 있으면 실제로 보낸 검색어를 그 원문 기준으로 다시 검사한다. source_verified는 원문 파일을 읽어
    input.sha256을 다시 만든 값과 대조했는지다(파생 문서 한계의 문장을 고른다). images_verified는 --image로 읽어 추출본과
    대조한 이미지 id, machine은 withhold가 적은 기계 인식 식별자 지적의 ID다(이미지 입력, ADR 0013). legacy는 QR 코드 확인 칸(qr_check)이 없던 0.8까지의
    초안인지다. run이 초안의 버전으로 정해 넘기고, 넘기지 않으면 빠진 칸은 확인하지 않은 것이다(ADR 0017).
    copyright_legacy는 남의 저작물 확인 칸(copyright_check)이 없던 0.10까지의 초안인지다. 그 초안에 칸이 없으면 판정은 바꾸지
    않는다. Markdown과 요약은 그대로이고, JSON은 schema_version만 다르다. 0.11 초안에서 빠진 칸은 확인하지 않은 것이다(ADR 0019).
    """
    machine = machine or {"unconfirmed": [], "confirmed": [], "unused": [], "fallback": [], "loose": []}
    report = copy.deepcopy(draft)
    limitations = list(report.get("limitations", []))
    fr = report["freshness"]
    timing = report["timing"]
    market = norm_market(report["market"])

    if timing["publish_at_assumed"]:
        limitations.append(LIMIT_PUBLISH_ASSUMED)
    if timing["timezone_assumed"]:
        limitations.append(LIMIT_TZ_ASSUMED)
    if market != "KR":
        limitations.append(LIMIT_MARKET_NOT_KR)
    else:
        # 비 KR 보고서를 초안으로 다시 쓰며 market만 KR로 바꾼 경우: 이 계산이 넣는 바로 그 문장만 뺀다(이슈 #37).
        limitations = [x for x in limitations if x != LIMIT_MARKET_NOT_KR]
    limitations.append(LIMIT_COMMUNITY)

    # 공백·보이지 않는 문자(U+200B 등)만 있는 검색어는 검색어로 치지 않는다. 규칙 검사는 원래 문자열로 한다.
    sent = [q for q in fr["queries"] if has_visible_text(q)]
    if check_text is not None:
        violations = query_problems(sent, check_text)
        fr["query_violations"] = [{"index": v["index"], "reasons": v["reasons"]} for v in violations]
    else:
        fr.pop("query_violations", None)
    fr["queries"] = [mask_query(q.strip(), names) for q in sent]

    insufficient = False
    if not fr["web_verified"]:
        insufficient = True
        limitations.append(LIMIT_NO_WEB)
    else:
        if fr["as_of"] is None:
            insufficient = True
            limitations.append(LIMIT_NO_AS_OF)
        if not fr["queries"]:
            insufficient = True
            limitations.append(LIMIT_NO_QUERIES)
        missing = [w for w in REQUIRED_WINDOWS if w not in fr["windows_checked"]]
        if missing:
            insufficient = True
            limitations.append(LIMIT_MISSING_WINDOWS.format(missing=", ".join(missing)))
    if fr.get("query_violations"):
        limitations.insert(0, LIMIT_QUERY_VIOLATIONS.format(
            count=len(fr["query_violations"]), indexes=", ".join(str(v["index"]) for v in fr["query_violations"])))
    if report["dimensions"]["social_context"]["level"] is None:
        insufficient = True
        limitations.append(LIMIT_NO_SOCIAL)

    recheck = False
    if fr["as_of"] is not None:
        as_of = parse_datetime(fr["as_of"], market=market)
        publish_at = parse_datetime(timing["publish_at"], market=market)
        recheck = publish_at - as_of > RECHECK_GAP
    if recheck:
        limitations.append(LIMIT_RECHECK)
    timing["recheck_before_publish"] = recheck

    # 판정 기준 시각 이후·게시일 미상 자료는 근거에서 빼되, 경고로 기록에 남긴다.
    cutoff = judgment_cutoff(report)
    for f in report["findings"]:
        for ev in f["evidence"]:
            reason = ineffective_reason(ev, cutoff, report)
            if reason is not None:
                ev["warnings"] = list(dict.fromkeys([*ev.get("warnings", []), reason]))

    findings = report["findings"]
    for f in findings:
        f.setdefault("judged_severity", judged_severity(f))
    screen = [f["id"] for f in findings if location_kind(f["location"]) in SCREEN_LOCATION_KINDS]
    capped = [f["id"] for f in findings if f["judged_severity"] != f["severity"] and f["id"] not in screen
              and f["id"] not in machine["unconfirmed"]]
    if capped:
        limitations.append(LIMIT_UNPROVABLE.format(ids=", ".join(capped), cap=UNPROVABLE_SEVERITY_CAP))
    low_kept = [f["id"] for f in findings if low_without_reason(f)]
    screen_reviewed = [i for i in screen if i not in low_kept]
    if screen_reviewed:
        limitations.append(LIMIT_SCREEN.format(ids=", ".join(screen_reviewed), cap=UNPROVABLE_SEVERITY_CAP))
    if low_kept:
        limitations.append(LIMIT_COPYRIGHT_LOW.format(ids=", ".join(low_kept)))
    loose = machine.get("loose", [])
    identified = [i for i in machine["unconfirmed"] if i not in loose]
    if identified:
        limitations.append(LIMIT_MACHINE_ID.format(ids=", ".join(identified), cap=UNPROVABLE_SEVERITY_CAP))
    loose_capped = [i for i in loose if i in machine["unconfirmed"]]
    if loose_capped:
        limitations.append(LIMIT_LOOSE_QUOTE.format(ids=", ".join(loose_capped), cap=UNPROVABLE_SEVERITY_CAP))
    if machine["confirmed"]:
        limitations.append(LIMIT_HUMAN_CHECKED.format(ids=", ".join(machine["confirmed"])))
    if machine.get("fallback"):
        limitations.append(LIMIT_MACHINE_ID_FALLBACK.format(ids=", ".join(machine["fallback"])))
    if findings:
        max_severity = max((f["judged_severity"] for f in findings), key=SEVERITY_ORDER.index)
        top = [f for f in findings if f["judged_severity"] == max_severity]
        confidence = min((f["confidence"] for f in top), key=CONFIDENCE_ORDER.index)
    else:
        max_severity = "none"
        reviewed = [d["confidence"] for d in report["dimensions"].values() if d["level"] is not None]
        confidence = min(reviewed, key=CONFIDENCE_ORDER.index) if reviewed else "low"

    coverage_complete = apply_coverage(report, limitations)
    if report["input"].get("derived_from") is not None:
        # 계산 필드: 초안 값은 쓰지 않는다. 이번 실행에서 원문 파일을 읽어 대조했는지다(보고서 표시의 기준).
        report["input"]["derived_from"]["document_verified"] = source_verified
        limitations.append(LIMIT_DERIVED_VERIFIED if source_verified else LIMIT_DERIVED_DECLARED)
    for m in report["input"].get("media", []):
        m.pop("file_verified", None)  # 계산 필드: 초안 값은 쓰지 않는다
    qr_checked = True
    video = video_item(report)
    if video is not None:
        qr_checked = video_qr(report, images_verified or set(), limitations)
    elif is_image_input(report):
        verified = images_verified or set()
        media = report["input"]["media"]
        for m in media:
            m["file_verified"] = m["id"] in verified
        limitations.append(LIMIT_IMAGE)
        done = [m["id"] for m in media if m["file_verified"]]
        missed = [m["id"] for m in media if not m["file_verified"]]
        if done:
            limitations.append(LIMIT_IMAGE_FILES_VERIFIED.format(ids=", ".join(done)))
        if missed:
            limitations.append(LIMIT_IMAGE_FILES_UNVERIFIED.format(ids=", ".join(missed)))
        for m in media:
            if m["metadata_kinds"]:
                limitations.append(LIMIT_IMAGE_METADATA.format(id=m["id"], kinds=metadata_text(m["metadata_kinds"])))
        limitations.append(LIMIT_IMAGE_METADATA_SCOPE)
        if legacy and not any("qr_check" in m for m in media):
            # 이 칸이 없던 때의 초안: 판정을 바꾸지 않고 기록이 없다고만 적는다(ADR 0017).
            limitations.append(LIMIT_QR_UNRECORDED.format(ids=", ".join(m["id"] for m in media)))
        else:  # 빠진 칸은 확인하지 않은 것이다. 칸이 하나라도 있으면 초안의 버전 번호가 옛것이어도 같다
            for m in media:
                m.setdefault("qr_check", {"result": "not_checked", "finding_ids": []})
            limitations.append(LIMIT_QR_SCOPE)
            missed_qr = [m["id"] for m in media if m["qr_check"]["result"] == "not_checked"]
            qr_checked = not missed_qr
            if missed_qr:
                limitations.append(LIMIT_QR_NOT_CHECKED.format(ids=", ".join(missed_qr)))
    elif report["input"].get("media"):
        limitations.append(LIMIT_MEDIA_UNVERIFIED)
    if subtitle_format(report["input"]["path"]) is not None:
        limitations.append(LIMIT_SUBTITLE)
    copyright_checked = True
    if "copyright_check" not in report and not copyright_legacy:
        marked = [f["id"] for f in findings
                  if f["basis"]["type"] == "content_property" and f["basis"].get("property") == "third_party_work"]
        report["copyright_check"] = {"result": "not_checked", "finding_ids": marked}
    if "copyright_check" in report:
        limitations.append(LIMIT_COPYRIGHT_SCOPE)
        if report["copyright_check"]["result"] == "not_checked":
            copyright_checked = False
            limitations.append(LIMIT_COPYRIGHT_NOT_CHECKED)

    grade, status = SEVERITY_OUTCOME[max_severity]
    if insufficient or (not (coverage_complete and qr_checked and copyright_checked)
                        and status == "no_material_risk_found"):
        # 검토 범위가 모자라거나(ADR 0010) 이미지의 QR 코드 확인(ADR 0017)이나 남의 저작물 확인(ADR 0019)을 빠뜨렸으면
        # 위험을 찾지 못했다고 말하지 않는다. 찾은 위험(review_required 이상)은 그대로 둔다.
        grade, status, confidence = None, "insufficient_evidence", "low"

    reasons = report["manual_review"]["reasons"]
    if reasons and status == "no_material_risk_found":
        status = "review_required"

    report["status"] = status
    report["grade"] = grade
    report["max_severity"] = max_severity
    report["confidence"] = confidence
    sources = report["manual_review"].get("sources") or reason_sources(report)
    report["manual_review"] = {"required": bool(reasons), "reasons": list(reasons), "sources": sources}
    report["limitations"] = _merge_limitations(limitations)
    return report


def sampling_gaps(video: dict, sheets: list[dict]) -> list[tuple[int, int]]:
    """뽑은 장면 기록의 빈 구간 [(시작 ms, 끝 ms)]. 간격의 두 배(GAP_FACTOR)보다 긴 공백만 센다(ADR 0018 결정 4).

    영상 처음(0)부터 첫 장면, 이웃한 장면 사이, 마지막 장면부터 영상 끝(duration_ms)까지를 본다. ffmpeg의 select는 간격보다
    1ms 짧은 시간이 지난 첫 장면을 고르므로, 이어진 기록에서 장면 사이는 간격에 원본의 장면 하나 길이를 더한 것을 넘지 않는다.
    장면 수가 길이/간격과 같은지는 보지 않는다(가변 프레임률이면 다를 수 있다). 빠진 모음 사진 앞뒤는 그 사진의 경고가 맡는다.
    """
    s = video["sampling"]
    limit = s["interval_ms"] * GAP_FACTOR
    spans = []
    if s["first_ms"] > limit:
        spans.append((0, s["first_ms"]))
    prev = None  # (모음 사진 번호, 마지막 장면 시각)
    for m in sorted(sheets, key=lambda m: m["video_sheet"]["number"]):
        times, number = m["video_sheet"]["times_ms"], m["video_sheet"]["number"]
        if prev is not None and prev[0] + 1 == number and times and times[0] - prev[1] > limit:
            spans.append((prev[1], times[0]))
        spans.extend((a, b) for a, b in zip(times, times[1:]) if b - a > limit)
        if times:
            prev = (number, times[-1])
    if video["duration_ms"] - s["last_ms"] > limit:
        spans.append((s["last_ms"], video["duration_ms"]))
    return spans


def video_qr(report: dict, verified: set, limitations: list[str]) -> bool:
    """영상 속 QR 코드 확인(ADR 0018)의 계산 필드와 한계. 영상의 QR 코드 확인이 not_checked가 아니면 True.

    영상 항목의 qr_check는 모음 사진마다의 결과로 정한다: 하나라도 찾았으면 found(지적 ID는 사진 순서로), 그렇지 않고 빠진
    모음 사진이 있거나, 계산 단계가 대조하지 못한 사진이 있거나, 확인하지 못한 사진이 있거나, 장면 기록에 빈 구간
    (sampling_gaps)이 있으면 not_checked, 모두 찾지 못했으면 none_seen이다. none_seen도 뽑은 장면에서 찾지 못했다는 뜻일 뿐이다.
    """
    media = report["input"]["media"]
    video = video_item(report)
    sheets = sheet_items(report)
    for m in media:
        m["file_verified"] = m["id"] in verified
    s = video["sampling"]
    interval = interval_text(s["interval_ms"])
    limitations.append(LIMIT_VIDEO_SCOPE.format(id=video["id"], interval=interval, frames=s["frames"], sheets=s["sheets"]))
    limitations.append(LIMIT_VIDEO_MISSES.format(interval=interval))
    limitations.append(LIMIT_VIDEO_LINK)
    limitations.append((LIMIT_VIDEO_FILE_VERIFIED if video["file_verified"] else LIMIT_VIDEO_FILE_UNVERIFIED).format(id=video["id"]))
    done = [m for m in sheets if m["file_verified"]]
    missed = [m for m in sheets if not m["file_verified"]]
    if done:
        limitations.append(LIMIT_SHEETS_VERIFIED.format(done=len(done), total=len(sheets)))
    if missed:
        limitations.append(LIMIT_SHEETS_UNVERIFIED.format(ids=", ".join(m["id"] for m in missed)))
    for m in sheets:
        if m["metadata_kinds"]:
            limitations.append(LIMIT_IMAGE_METADATA.format(id=m["id"], kinds=metadata_text(m["metadata_kinds"])))
    limitations.append(LIMIT_IMAGE_METADATA_SCOPE)
    if s["missing_sheets"]:
        # 빠진 사진의 장면 시각은 추출본에 없다. 앞뒤 사진의 시각으로 범위를 적는다.
        spans = []
        for n in s["missing_sheets"]:
            before = [m for m in sheets if m["video_sheet"]["number"] < n]
            after = [m for m in sheets if m["video_sheet"]["number"] > n]
            start = stamp_text(before[-1]["video_sheet"]["times_ms"][-1]) if before else stamp_text(s["first_ms"])
            end = stamp_text(after[0]["video_sheet"]["times_ms"][0]) if after else stamp_text(s["last_ms"])
            spans.append(f"{start}~{end} 사이")
        limitations.append(LIMIT_SHEETS_MISSING.format(numbers=", ".join(str(n) for n in s["missing_sheets"]),
                                                       spans=", ".join(spans)))
    for m in sheets:
        m.setdefault("qr_check", {"result": "not_checked", "finding_ids": []})
    limitations.append(LIMIT_QR_SCOPE)
    unchecked = [m for m in sheets if m["qr_check"]["result"] == "not_checked"]
    if unchecked:
        limitations.append(LIMIT_SHEETS_NOT_CHECKED.format(ids=", ".join(m["id"] for m in unchecked),
                                                           spans=sheet_spans(unchecked)))
    gaps = sampling_gaps(video, sheets)
    if gaps:
        limitations.append(LIMIT_SAMPLING_GAPS.format(interval=interval, spans=", ".join(
            f"{stamp_text(a)}~{stamp_text(b)}" for a, b in gaps)))
    found = list(dict.fromkeys(i for m in sheets for i in m["qr_check"]["finding_ids"]))
    if found:
        result = "found"
    elif s["missing_sheets"] or missed or unchecked or gaps:
        result = "not_checked"
    else:
        result = "none_seen"
    video["qr_check"] = {"result": result, "finding_ids": found}
    return result != "not_checked"


def _merge_limitations(items: list[str]) -> list[str]:
    """같은 한계를 한 줄로 합친다(처음 나온 자리). 같은 글자의 도구 문장(ToolText)이 하나라도 있으면 그것을 남긴다."""
    merged = {}
    for x in items:
        if x not in merged or isinstance(x, ToolText):
            merged[x] = x
    return list(merged.values())


def mask_limitations(items: list[str], names: tuple[str, ...]) -> list[str]:
    """초안에서 온 한계는 가리고, 이 계산이 넣은 문장(ToolText)은 그대로 둔다(이슈 #52)."""
    return [str(x) if isinstance(x, ToolText) else mask_pii(x, names) for x in items]


def unreviewed_spans(duration_ms: int, reviewed: list[dict]) -> list[dict]:
    """0부터 duration_ms까지 중 reviewed 구간들이 덮지 않은 구간(시작 순). 정수 비교만 한다."""
    gaps, cursor = [], 0
    for r in sorted(reviewed, key=lambda r: (r["start_ms"], r["end_ms"])):
        if r["start_ms"] > cursor:
            gaps.append({"start_ms": cursor, "end_ms": r["start_ms"]})
        cursor = max(cursor, r["end_ms"])
    if cursor < duration_ms:
        gaps.append({"start_ms": cursor, "end_ms": duration_ms})
    return gaps


def apply_coverage(report: dict, limitations: list[str]) -> bool:
    """검토 범위의 계산 필드(unreviewed_ranges, complete)를 채우고, 범위가 전체인지 돌려준다.

    범위가 모자라다: 본 구간의 합이 0~duration_ms를 다 덮지 못하거나, 본 장면 수가 장면 수보다 작거나, input.media에
    음성·영상이 있는데 시간 범위(duration_ms, reviewed_ranges)가 없다(coverage 자체가 없는 경우 포함, ADR 0010).
    음성·영상이 없고 coverage도 없으면(텍스트 입력, 자막·정지 이미지만 있는 입력) 검사하지 않고 True다.
    """
    coverage = report.get("coverage")
    timed = any(m["kind"] in ("audio", "video") for m in report["input"].get("media", []))
    if coverage is None and video_item(report) is not None:
        return False  # 영상 모음 사진: 띄엄띄엄 본 장면이라 전체가 아니다. 한계는 video_qr가 적는다(ADR 0018)
    if coverage is None:
        if timed:
            limitations.append(LIMIT_COVERAGE_NO_TIME)
        return not timed
    limitations.append(LIMIT_COVERAGE_DECLARED)
    details = []
    if "duration_ms" in coverage:
        gaps = unreviewed_spans(coverage["duration_ms"], coverage["reviewed_ranges"])
        coverage["unreviewed_ranges"] = gaps
        if gaps:
            details.append("보지 않은 구간 " + ", ".join(span_text(g["start_ms"], g["end_ms"]) for g in gaps))
    else:
        coverage.pop("unreviewed_ranges", None)
    if "scenes_total" in coverage and coverage["scenes_reviewed"] < coverage["scenes_total"]:
        details.append(f"본 장면 {coverage['scenes_reviewed']}/{coverage['scenes_total']}")
    complete = not details and not (timed and "duration_ms" not in coverage)
    coverage["complete"] = complete
    if details:
        limitations.append(LIMIT_COVERAGE.format(detail="; ".join(details)))
    if timed and "duration_ms" not in coverage:
        limitations.append(LIMIT_COVERAGE_NO_TIME)
    return complete


def mask_tree(value, names: tuple[str, ...] = (), key: str | None = None):
    """보고서의 모든 사람용 문자열에서 개인정보 후보와 원문의 이름을 통일 표기로 가린다.

    출처 URL은 판정이 끝난 뒤 표시용(display_url)으로 바꾼다. 시각·해시 같은 기계 값은 둔다.
    """
    if isinstance(value, dict):
        return {k: mask_tree(v, names, k) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_tree(v, names, key) for v in value]
    if isinstance(value, str) and key == "url":
        return display_url(value, names)
    if isinstance(value, str) and key not in _NO_MASK_KEYS:
        return mask_pii(value, names)
    return value


def _market_normalized(draft: dict) -> dict:
    """market을 정규화(norm_market)한 사본. 길이 검증을 extract_content.py --market과 같은 값으로 하려고 쓴다(이슈 #37).

    공백만 있는 값은 정규화하면 빈 값이 되어 검증에서 걸린다. 보고서의 market은 초안 값 그대로 둔다.
    """
    if isinstance(draft.get("market"), str):
        return {**draft, "market": norm_market(draft["market"])}
    return draft


def run(draft: dict, extracted: dict | None = None, raw: bytes | None = None,
        images: dict | None = None, video: dict | None = None) -> tuple[dict | None, list[str]]:
    """검사와 계산을 한 번에 한다. (보고서, 오류 목록)을 돌려준다.

    extracted는 extract_content.py의 출력, raw는 원문 파일의 바이트다. CLI는 둘 다 넘긴다(원문을 읽지
    못했으면 raw=None). raw가 없으면 content_property 지적은 보류되고 한계에 적힌다. extracted가 없으면
    (라이브러리 호출) 검색어 사후 검사는 raw가 있을 때만 한다. images는 --image로 넘긴 이미지 파일(파일 이름 -> 바이트,
    읽지 못했으면 None)이다(이미지 입력, image_rules). 영상 속 QR 코드 확인이면 images는 --video-sheets 폴더의 모음 사진
    기록이고, video는 그 폴더의 장면 기록과 --video로 잰 영상의 해시다(ADR 0018).
    """
    if not isinstance(draft, dict) or not draft:
        return None, ["초안이 비어 있거나 JSON 객체가 아니다"]
    if extracted is not None:
        problem = _extract_shape_problem(extracted)
        if problem:
            return None, [problem]
    staged = isolate_evidence({**COMPUTED_PLACEHOLDERS, **draft})
    legacy = staged.get("schema_version") in PRE_QR_SCHEMA_VERSIONS
    copyright_legacy = staged.get("schema_version") in PRE_COPYRIGHT_SCHEMA_VERSIONS
    if staged.get("schema_version") in LEGACY_SCHEMA_VERSIONS:
        # 0.6~0.10 초안은 고치지 않고 받는다. 보고서는 현재 버전이다(ADR 0010, 0013, 0017, 0018, 0019)
        staged["schema_version"] = SCHEMA_VERSION
    if isinstance(staged.get("limitations"), list):  # 초안의 한계는 라이브러리로 상수를 넘겨도 초안의 글이다
        staged["limitations"] = [str(x) if isinstance(x, ToolText) else x for x in staged["limitations"]]
    # 보고서에는 초안의 market을 그대로 쓰므로 원래 값과 정규화한 값이 모두 형식을 만족해야 한다(이슈 #52).
    errors = list(dict.fromkeys(validate(_market_normalized(staged)) + validate(staged)))
    if errors:
        return None, errors
    source_text, errors = verify_source(staged, extracted, raw)
    if errors:
        return None, errors
    problem = derived_problem(staged)
    if problem:
        return None, [problem]
    images_verified, errors = image_rules(staged, extracted, images, video)
    if errors:
        return None, errors
    item = video_item(staged)
    if item is not None:
        item.pop("qr_check", None)  # 계산 필드: 모음 사진마다의 결과로 채운다(video_qr)
    if extracted is not None:
        # 후보 형식은 모든 입력에서 본다. 확정 식별자의 사유(add_identifier_source)가 이 목록에 기댄다(이슈 #65).
        # 줄 항목 형식은 원문 없이 줄 글자를 보는 이미지 입력에서만 본다.
        image_input = is_image_input(staged)
        checks = (("lines", _lines_shape_problem),) if image_input else ()
        for key, check in (*checks, ("pii_candidates", _candidates_shape_problem)):
            problem = check(extracted)
            if problem:
                redo = " 옮겨 적은 문서와 이미지로 1단계를 다시 한다" if image_input else " 원문으로 1단계(extract_content.py)를 다시 한다"
                return None, [f"추출본(--extract)의 {key}가 extract_content.py의 출력 형식이 아니다({problem})." + redo]
    if is_image_input(staged):
        # 이미지 대조·기계 인식 판정의 문장도 계산 단계만 쓴다. ID만 다르고 글자가 같은 초안 한계(이전 보고서를 초안으로 다시
        # 넣은 경우)는 받지 않고 이번 실행의 문장만 compute가 넣는다.
        staged["limitations"] = [x for x in staged["limitations"]
                                 if not any(p.fullmatch(x) for p in IMAGE_COMPUTED_PATTERNS)]
    if staged["input"].get("derived_from") is not None:
        # 파생 문서 대조 결과의 두 문장은 계산 단계만 쓴다. 글자가 정확히 같은 초안 한계는 받지 않고, 이번 실행에 맞는
        # 문장만 compute가 한 번 넣는다. 한 글자라도 다르면 초안의 글로 남아 가려진다(이슈 #52와 같은 방식).
        staged["limitations"] = [x for x in staged["limitations"] if x not in DERIVED_LIMITATIONS]
    if source_text is not None:
        mark_extractor_limitation(staged, raw)
    # content_property는 보류 여부와 관계없이 사람이 봐야 한다. 사유마다 출처(초안 또는 finding ID)를 남긴다.
    for f in staged["findings"]:
        f.pop("judged_severity", None)  # 계산 필드: 초안 값은 쓰지 않는다
    sources = reason_sources(staged)
    staged["manual_review"]["reasons"] = list(dict.fromkeys(s["reason"] for s in sources))
    staged["manual_review"]["sources"] = sources
    try:
        errors = check_rules(staged)
    except SOURCE_ERRORS as e:
        errors = [str(e)]
    errors += critical_reason_errors(staged["findings"], sources)
    fmt = subtitle_format(staged["input"]["path"])
    cues = parse_subtitle(source_text.splitlines(), fmt).cues if source_text is not None and fmt else None
    if cues is not None and not errors:
        errors += cue_range_errors(staged, cues)
    if errors:
        return None, errors
    if source_text is not None:
        check_text = content_text(raw, staged["input"]["path"])  # 텍스트 입력은 source_text와 같다
    elif extracted is not None:
        check_text = "\n".join(str(ln.get("text", "")) for ln in extracted["lines"] if isinstance(ln, dict))
    else:
        check_text = None
    names = known_names(check_text or "")
    machine = {"unconfirmed": [], "confirmed": [], "unused": [], "fallback": [], "loose": []} if is_image_input(staged) else None
    if "copyright_check" not in staged and not copyright_legacy:
        # 0.11 초안에서 빠진 칸은 확인하지 않은 것이다. 근거 부족으로 보류될 지적의 ID도 남기도록 보류 전에 채운다(ADR 0019).
        staged["copyright_check"] = {"result": "not_checked", "finding_ids": [
            f["id"] for f in staged["findings"]
            if f["basis"]["type"] == "content_property" and f["basis"].get("property") == "third_party_work"]}
    try:
        withheld = withhold(staged, source_text, cues, names, machine,
                            extracted if isinstance(extracted, dict) else None)
        if machine is not None:
            if machine["unused"]:
                return None, [f"{fid}: human_check는 인용 범위에 확정 식별자(전화번호, 이메일, 주민등록번호)가 든 지적에만 쓴다."
                              " 이 지적의 인용 범위에서는 찾지 못했다" for fid in dict.fromkeys(machine["unused"])]
            # 기계 인식 식별자의 지적은 근거 유형과 관계없이 personal_information 사유가 그 지적에 묶인다(ADR 0013 6절).
            extra = [{"reason": "personal_information", "source": fid}
                     for fid in machine["unconfirmed"] + machine["confirmed"]]
            known = {(x["reason"], x["source"]) for x in staged["manual_review"]["sources"]}
            staged["manual_review"]["sources"] += [x for x in extra if (x["reason"], x["source"]) not in known]
            staged["manual_review"]["reasons"] = list(dict.fromkeys(x["reason"] for x in staged["manual_review"]["sources"]))
        if confirmed_identifiers(extracted, raw if source_text is not None else None, staged["input"]["path"]):
            add_identifier_source(staged["manual_review"])
        report = compute(staged, check_text, names, source_verified=source_text is not None,
                         images_verified=images_verified, machine=machine, legacy=legacy,
                         copyright_legacy=copyright_legacy)
    except SOURCE_ERRORS as e:  # 시간대 없는 비 KR 공개 시각 등 초안 수준의 값
        return None, [str(e)]
    report["withheld_findings"] = withheld
    if source_text is None and report["freshness"]["queries"]:
        # 원문 없이는 검색어에 든 이름(호칭 없는 반복)을 확인할 수 없어 내용을 내보내지 않는다.
        report["freshness"]["queries"] = [QUERY_UNVERIFIED] * len(report["freshness"]["queries"])
        report["limitations"].append(LIMIT_QUERIES_UNVERIFIED)
    if withheld:
        report["limitations"].append(LIMIT_WITHHELD.format(count=len(withheld), ids=", ".join(w["id"] for w in withheld)))
    if source_text is None:
        report["limitations"].append(LIMIT_SOURCE_UNVERIFIED_IMAGE if is_image_input(staged) else LIMIT_SOURCE_UNVERIFIED)
    limitations = mask_limitations(_merge_limitations(report["limitations"]), names)
    report = mask_tree(report, names)
    report["limitations"] = limitations  # 한계는 초안에서 온 것만 가린다(mask_limitations)
    errors = validate(report)
    return (report, []) if not errors else (None, errors)


def main(argv: list[str] | None = None) -> int:
    utf8_stdio()
    parser = ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("draft", help="분석 초안 JSON 경로")
    parser.add_argument("--extract", required=True, help="extract_content.py가 만든 extract.json 경로")
    parser.add_argument("--content", required=True, help="분석한 원문 파일 경로(무결성 확인과 인용 대조에 쓴다)")
    parser.add_argument("--image", action="append", default=None, metavar="PATH",
                        help="이미지 입력이면 1단계에 넘긴 이미지 파일(여러 장이면 여러 번). 추출본과 해시를 대조한다")
    parser.add_argument("--video-sheets", action="append", default=None, metavar="DIR",
                        help="영상 속 QR 코드 확인이면 1단계에 넘긴 모음 사진 폴더. 모음 사진과 장면 기록을 추출본과 대조한다")
    parser.add_argument("--video", action="append", default=None, metavar="PATH", help="영상 속 QR 코드 확인이면 1단계에 넘긴 영상 파일(해시를 대조한다)")
    parser.add_argument("-o", "--output", default="-", help="보고서 JSON 경로(기본: 표준 출력)")
    args = parser.parse_args(argv)
    return run_guarded(lambda: _run(args))


def _run(args) -> int:
    draft, extracted = read_json_file(args.draft), read_json_file(args.extract)
    for label, value in (("초안", draft), ("추출본(--extract)", extracted)):
        if not isinstance(value, dict) or not value:
            print(f"draft: {label}이 비어 있거나 JSON 객체가 아니다", file=sys.stderr)
            return EXIT_CHECK_FAILED
    notes = []  # 경고·참고는 보고서를 쓴 뒤에만 낸다(실패하면 진단 줄만 남게)
    image_input = isinstance(draft.get("input"), dict) and draft["input"].get("kind") == "image"
    try:
        raw = Path(args.content).read_bytes()
    except (OSError, ValueError):
        raw = None
        if image_input:  # 화면 지적(image_region)은 원문 없이도 판정에 남는다
            notes.append("경고: 원문(--content)을 읽지 못했다. 옮겨 적은 문서의 줄 위치에 있는 content_property 지적은 판정에"
                         " 쓰지 않는다")
        else:
            notes.append("경고: 원문(--content)을 읽지 못했다. content_property 지적은 판정에 쓰지 않는다")

    video_input = isinstance(extracted.get("video"), dict)
    if not single_video_args(args.video, args.video_sheets):
        print(f"draft: {ONE_VIDEO}", file=sys.stderr)
        return EXIT_CHECK_FAILED
    args.video = (args.video or [None])[0]
    args.video_sheets = (args.video_sheets or [None])[0]
    if args.video_sheets is not None or args.video is not None:
        if args.image:
            print("draft: --video-sheets와 --image는 함께 쓰지 않는다", file=sys.stderr)
            return EXIT_CHECK_FAILED
        if not video_input:
            print("draft: --video-sheets와 --video는 영상 속 QR 코드 확인(extract_content.py --video-sheets)의 초안에만 쓴다",
                  file=sys.stderr)
            return EXIT_CHECK_FAILED
    video, images = None, {}
    if video_input and args.video_sheets is not None:
        try:
            scan = scan_folder(args.video_sheets)
        except FileReadError:
            scan = None
            notes.append("경고: 모음 사진 폴더(--video-sheets)를 읽지 못했다. 추출본과 대조하지 않는다")
        except VideoSheetError as e:
            print(f"draft: {error_line(f'모음 사진 폴더(--video-sheets)가 추출본과 맞지 않는다: {e}')}", file=sys.stderr)
            return EXIT_CHECK_FAILED
        if scan is not None:
            video = {"duration_ms": scan["duration_ms"], "sampling": sampling_record(scan)}
            for number, path in sorted(scan["sheets"].items()):
                try:
                    data = read_image_file(path)
                except (FileReadError, ImageError):
                    images[path.name] = None
                    notes.append(error_line(f"경고: 모음 사진 {path.name}을 읽지 못했다. 추출본의 해시와 대조하지 않는다"))
                    continue
                try:
                    images[path.name] = sheet_record(data, path, number, "M000", scan["times_ms"])
                except (ImageError, VideoSheetError):
                    images[path.name] = {}  # 깨진 파일: image_rules가 해시 불일치로 거절한다
                del data
    elif video_input:
        notes.append("경고: 모음 사진 폴더(--video-sheets)를 넘기지 않아 모음 사진과 장면 기록을 추출본과 대조하지 않았다")
    if video_input and args.video is not None:
        try:
            sha, size = hash_video(args.video)
            video = {**(video or {}), "sha256": sha, "size_bytes": size}
        except FileReadError:
            notes.append("경고: 영상(--video)을 읽지 못했다. 추출본의 해시와 대조하지 않는다")
    if video is not None and "sampling" not in video:
        video = {**video, "duration_ms": extracted["video"].get("duration_ms"),
                 "sampling": extracted["video"].get("sampling")}  # 폴더 없이 영상 해시만 대조한다

    paths = args.image or []
    names = [Path(p).name for p in paths]
    if len(paths) > MAX_IMAGES:
        print(f"draft: --image는 {MAX_IMAGES}장까지 넘길 수 있다", file=sys.stderr)
        return EXIT_CHECK_FAILED
    dupes = duplicates(names)
    if dupes:
        print(f"draft: {error_line(f'--image에 같은 파일 이름({dupes[0]})을 두 번 넘겼다')}", file=sys.stderr)
        return EXIT_CHECK_FAILED
    # images: 파일 이름 -> 기록(바이트는 파일마다 읽고 버린다). 읽지 못하면 None, 받을 수 없는 내용이면 빈 dict
    for path, name in zip(paths, names):
        try:
            data = read_image_file(path)
        except FileReadError:
            images[name] = None
            notes.append(error_line(f"경고: 이미지(--image) {name}을 읽지 못했다. 추출본의 해시와 대조하지 않는다"))
            continue
        except ImageError:  # 크기 상한을 넘는 파일: 추출 단계가 받지 않았을 파일이다
            print(f"draft: {error_line(f'이미지(--image) {name}이 추출본(images)의 기록과 다르다(크기 상한을 넘는다)')}",
                  file=sys.stderr)
            return EXIT_CHECK_FAILED
        try:
            images[name] = image_record(data, name, "M000")
        except ImageError:
            images[name] = {}  # 깨진 파일: image_rules가 해시 불일치로 거절한다
        del data

    report, errors = run(draft, extracted, raw, images, video)
    if errors:
        for e in errors:
            print(f"draft: {error_line(e)}", file=sys.stderr)  # 오류 문구는 원문 값을 싣지 않지만 한 번 더 가린다
        return EXIT_CHECK_FAILED
    write_json(report, args.output)  # 쓰지 못하면 아래 경고·참고 없이 한 줄 오류로 끝난다
    if is_image_input(report) and not video_input:
        # 이름은 가리기 전의 초안 값으로 맞춘다(보고서의 path는 가려져 있을 수 있다). run이 초안을 검증했다.
        missing = [m["id"] for m in draft["input"]["media"] if m["path"] not in images]
        if missing:
            notes.append(f"경고: 이미지 {', '.join(missing)}을 --image로 넘기지 않아 추출본의 해시와 대조하지 않았다")
    for note in notes:
        print(note, file=sys.stderr)
    violations = report["freshness"].get("query_violations", [])
    if violations:
        detail = "; ".join(f"{v['index']}번째({', '.join(v['reasons'])})" for v in violations)
        print(f"경고: 규칙을 어긴 검색어 {len(violations)}개를 보냈다: {detail}", file=sys.stderr)
    for w in report["withheld_findings"]:
        print(f"참고: {w['id']}를 근거 부족으로 판정에서 뺐다: {'; '.join(w['reasons'])}", file=sys.stderr)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
