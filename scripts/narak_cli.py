"""스크립트 공용 CLI 규칙: 종료 코드, 한 줄 오류, 파일 읽기·쓰기(ADR 0007).

종료 코드는 네 스크립트(extract_content, search_support, calculate_status, generate_report)에 같다.
    0  성공.
    1  그 스크립트가 맡은 검사에서 걸림. search_support.py check-queries의 검색어 거절,
       calculate_status.py의 초안 검증 실패("draft: "), generate_report.py의 보고서 스키마 실패("schema: ")뿐이다.
    2  실행 오류. 인자(argparse의 "usage:"), 파일 읽기·쓰기, JSON 형식, 입력값.
       표준 오류는 "오류: "로 시작하는 한 줄이다. 첫머리로 종류를 가린다:
       "오류: 파일을 읽을 수 없다: ", "오류: 파일을 쓸 수 없다: ", 그 밖의 "오류: ".

오류 줄은 개인정보 후보를 통일 표기로 가리고(narak_text.mask_pii), 줄바꿈 문자를 이스케이프해 한 줄로 쓴다.
입력 파일의 내용은 싣지 않는다. 예상하지 못한 예외도 트레이스백 대신 예외 이름과 위치만 적고 2로 끝낸다.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Callable

from narak_lib import dump_json
from narak_text import mask_pii

EXIT_OK = 0
EXIT_CHECK_FAILED = 1
EXIT_ERROR = 2

# str.splitlines()가 줄을 나누는 문자. 오류 메시지를 한 줄로 유지하려고 이스케이프한다.
_LINE_BREAKS = {c: c.encode("unicode_escape").decode("ascii")
                for c in "\n\r\v\f\x1c\x1d\x1e\x85  "}


def one_line(text: str) -> str:
    return text.translate(str.maketrans(_LINE_BREAKS))


def error_line(message: str) -> str:
    """표준 오류에 쓸 한 줄. 개인정보 후보를 가리고 줄바꿈을 이스케이프한다."""
    return one_line(mask_pii(str(message)))


class CliError(Exception):
    """실행 오류(종료 코드 2). 메시지는 "오류: " 뒤에 한 줄로 나간다."""


class FileReadError(CliError):
    def __init__(self, path, reason: str):
        super().__init__(f"파일을 읽을 수 없다: {path} ({reason})")


class FileWriteError(CliError):
    def __init__(self, path, reason: str):
        super().__init__(f"파일을 쓸 수 없다: {path} ({reason})")


def _is_dir(path) -> bool:
    try:
        return Path(path).is_dir()
    except (OSError, ValueError):
        return False


def _os_reason(path, e: Exception) -> str:
    if _is_dir(path):
        return "폴더다"
    return getattr(e, "strerror", None) or type(e).__name__


def read_bytes_file(path) -> bytes:
    """파일을 바이트로 읽는다. 읽을 수 없으면 FileReadError(한 줄 사유)를 낸다."""
    try:
        return Path(path).read_bytes()
    except (OSError, ValueError) as e:
        raise FileReadError(path, _os_reason(path, e)) from e


def decode_utf8(raw: bytes, path) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise FileReadError(path, "UTF-8 텍스트가 아니다") from e


def read_text_file(path) -> str:
    """UTF-8 텍스트 파일을 읽는다. 읽을 수 없으면 FileReadError를 낸다."""
    return decode_utf8(read_bytes_file(path), path)


def read_json_file(path):
    """JSON 파일을 읽는다. 파일을 읽을 수 없으면 FileReadError, 형식이 틀리면 CliError를 낸다.

    형식 오류 메시지에는 위치(행, 열)만 넣고 내용은 넣지 않는다.
    """
    text = read_text_file(path)
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise CliError(f"JSON 형식이 아니다: {path} ({e.lineno}행 {e.colno}열)") from e
    except RecursionError as e:
        raise CliError(f"JSON 형식이 아니다: {path} (중첩이 너무 깊다)") from e


def check_output_path(path) -> None:
    """출력 경로가 이미 있는 폴더면 쓰기 전에 FileWriteError를 낸다. "-"(표준 출력)는 통과한다."""
    if path is not None and str(path) != "-" and _is_dir(path):
        raise FileWriteError(path, "폴더다")


def write_json(data, path) -> None:
    """JSON을 파일(상위 폴더를 만든다) 또는 표준 출력("-", None)에 쓴다. 쓸 수 없으면 FileWriteError."""
    try:
        dump_json(data, path)
    except (OSError, ValueError) as e:
        raise FileWriteError(path, _os_reason(path, e)) from e


def write_bytes_file(path, data: bytes) -> None:
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(data)
    except (OSError, ValueError) as e:
        raise FileWriteError(path, _os_reason(path, e)) from e


def print_error(message: str) -> None:
    print(f"오류: {error_line(message)}", file=sys.stderr)


def run_guarded(body: Callable[[], int]) -> int:
    """인자를 읽은 뒤의 본문을 실행한다. CliError와 예상하지 못한 예외를 한 줄 오류와 종료 코드 2로 바꾼다.

    예상하지 못한 예외는 메시지에 입력값이 들어 있을 수 있어 예외 이름과 위치(파일:행)만 적는다.
    """
    try:
        return body()
    except CliError as e:
        print_error(str(e))
        return EXIT_ERROR
    except Exception as e:  # noqa: BLE001 - 종료 코드 1을 검사 결과에만 쓰려고 모두 받는다
        frames = traceback.extract_tb(e.__traceback__)
        where = f" ({Path(frames[-1].filename).name}:{frames[-1].lineno})" if frames else ""
        print_error(f"처리하지 못한 오류: {type(e).__name__}{where}. 입력 파일의 구조를 확인한다")
        return EXIT_ERROR
