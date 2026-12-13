"""스크립트 공용 CLI 규칙: 종료 코드, 한 줄 오류, 파일 읽기·쓰기(ADR 0007).

종료 코드는 네 스크립트(extract_content, search_support, calculate_status, generate_report)에 같다.
    0  성공.
    1  그 스크립트가 맡은 검사에서 걸림. search_support.py check-queries의 검색어 거절,
       calculate_status.py의 초안 검증 실패("draft: "), generate_report.py의 보고서 스키마 실패("schema: ")뿐이다.
    2  실행 오류. 표준 출력에는 아무것도 쓰지 않는다(표준 출력에 쓰다가 실패하면 이미 넘어간 바이트는 되돌릴 수 없다).
       - 인자 오류: argparse가 "usage:"로 시작하는 사용법과 "<prog>: error: " 줄을 쓴다(여러 줄).
       - 그 밖: 표준 오류 전체가 "오류: "로 시작하는 한 줄이다. 첫머리로 종류를 가린다:
         "오류: 파일을 읽을 수 없다: ", "오류: 파일을 쓸 수 없다: ", 그 밖의 "오류: ".

"오류: " 줄, argparse의 "error: " 줄, calculate_status의 "draft: ", generate_report의 "schema: " 진단은 개인정보
후보(이메일, 전화번호, 주민등록번호, 호칭이 붙은 이름)를 통일 표기로 가리고(narak_text.mask_pii) 줄바꿈 문자를
이스케이프한다. 가림은 개인정보 후보에만 적용된다. 그 밖의 입력값(잘못된 시각 문자열, 허용값 밖의 값 등)은
진단에 실릴 수 있다. JSON 형식 오류는 위치(행, 열)만 적는다. 예상하지 못한 예외는 트레이스백 대신 예외 이름과
위치만 적고 2로 끝낸다. 사용자 중단(Ctrl+C)은 받지 않는다.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Callable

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


def is_stdout(path) -> bool:
    return path is None or str(path) == "-"


def json_bytes(data) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_stdout(data: bytes) -> None:
    """표준 출력에 바이트를 쓰고 비운다. 실패하면(파이프 끊김, 닫힌 표준 출력 등) FileWriteError("-").

    표준 출력에 바이트 층(buffer)이 없으면(같은 프로세스에서 io.StringIO로 바꾼 경우, buffer가 None이거나 write가
    없는 경우) 그 객체를 건드리지 않고 FileWriteError("-")를 낸다. 바이트 층과 그 write는 한 번씩만 조회하고, 검사한
    write를 그대로 부른다. 조회가 OSError나 ValueError(분리된 스트림 등)를 내면 쓰다가 실패한 경우로 다룬다.
    """
    _require_stdout()
    _guard_stdout(lambda: _stdout_buffer_write()(data))


def print_stdout(text: str) -> None:
    """표준 출력에 글을 print(text, end="")와 같은 바이트로 쓰고(Windows의 줄바꿈 변환 포함) 비운다.

    실패하면 write_stdout과 같이 FileWriteError("-").
    """
    _require_stdout()
    _guard_stdout(lambda: sys.stdout.write(text))


def _require_stdout() -> None:
    """쓰기 전에 표준 출력이 없으면(None) FileWriteError("-")를 낸다.

    쓰다가 실패한 스트림이 없으므로 _guard_stdout의 복구(os.devnull로 돌리기, 닫기)를 하지 않는다.
    """
    if sys.stdout is None:
        raise FileWriteError("-", "표준 출력이 없다")


def _stdout_buffer_write():
    """표준 출력 바이트 층의 write 메서드. 없으면(속성 없음, None, write 없음) FileWriteError("-")를 낸다.

    FileWriteError는 _guard_stdout이 받지 않으므로 복구 없이 그대로 나간다. 조회 중의 OSError·ValueError는
    _guard_stdout이 쓰기 실패로 다룬다.
    """
    try:
        buffer = sys.stdout.buffer
    except AttributeError:
        buffer = None
    write = None if buffer is None else getattr(buffer, "write", None)
    if not callable(write):
        raise FileWriteError("-", "표준 출력에 바이트를 쓸 수 없다")
    return write


def _guard_stdout(write: Callable[[], object]) -> None:
    """표준 출력에 쓰고 비운다. 실패하면 종료할 때 같은 스트림을 다시 비우지 않게 막고 FileWriteError("-")를 낸다.

    막는 방법은 표준 출력을 os.devnull로 돌리는 것이고(파이썬 문서의 방법), 그것이 실패하면 표준 출력을 닫는다.
    닫다가 나는 오류는 버린다(닫힌 스트림은 종료할 때 다시 비우지 않는다). 이미 파이프로 넘어간 바이트는 되돌릴 수 없다.
    """
    try:
        write()
        sys.stdout.flush()
    except (OSError, ValueError) as e:
        _silence_stdout()
        raise FileWriteError("-", getattr(e, "strerror", None) or type(e).__name__) from e


def _silence_stdout() -> None:
    """쓰기에 실패한 표준 출력을 os.devnull로 돌린다. 돌리지 못하면 닫는다.

    devnull을 연 임시 fd는 표준 출력의 fd와 다르면 성공·실패 모두에서 닫는다. 표준 출력의 fd(예: 1)가 이미 닫혀
    있어 os.open이 그 번호를 다시 받았으면 그 fd가 곧 표준 출력이므로 닫지 않는다.
    """
    target = devnull = None
    try:
        target = sys.stdout.fileno()
        devnull = os.open(os.devnull, os.O_WRONLY)
        if devnull != target:
            os.dup2(devnull, target)
    except (OSError, ValueError, AttributeError):
        try:
            sys.stdout.close()
        except (OSError, ValueError, AttributeError):
            pass
    finally:
        if devnull is not None and devnull != target:
            try:
                os.close(devnull)
            except OSError:
                pass


def write_output(path, data: bytes) -> None:
    """파일(상위 폴더를 만든다) 또는 표준 출력("-", None)에 쓴다. 쓸 수 없으면 FileWriteError."""
    if is_stdout(path):
        write_stdout(data)
    else:
        write_bytes_file(path, data)


def write_json(data, path) -> None:
    """JSON을 파일 또는 표준 출력("-", None)에 쓴다. 쓸 수 없으면 FileWriteError."""
    write_output(path, json_bytes(data))


def write_outputs(outputs: list[tuple[str, object, bytes]]) -> None:
    """출력 여러 개를 쓴다. 각 항목은 (옵션 이름, 경로, 내용)이다.

    표준 출력은 하나만 받고, 같은 파일을 두 번 받지 않는다(CliError). 같은 파일은 정규화한 경로(abspath, normcase)가
    같은 경우와, 두 경로가 모두 이미 있는 파일이고 장치·파일 번호가 같은 경우(하드 링크, Windows 짧은 이름, 심볼릭 링크)다.
    번호 비교는 양쪽 조회(os.stat)에 성공하고 파일 번호가 모두 0이 아닐 때만 한다. 한쪽이라도 조회에 실패하거나
    번호가 0이면, 아직 없는 경로와 같이 정규화한 경로로만 비교한다. 지원 범위는 일반 파일 경로다. NTFS의 데이터
    스트림(a.txt:one, a.txt:two)은 둘 다 이미 있으면 장치·파일 번호가 같아 같은 파일로 본다. 이미 있는 폴더는
    아무것도 쓰기 전에 거절한다.
    파일을 모두 쓴 뒤에 표준 출력을 쓴다. 그래서 파일 하나라도 쓰지 못하면 표준 출력은 비어 있다
    (먼저 쓴 파일은 남을 수 있다).
    """
    to_stdout = [name for name, path, _ in outputs if is_stdout(path)]
    if len(to_stdout) > 1:
        raise CliError(f"{'와 '.join(to_stdout)}을 둘 다 표준 출력(-)으로 쓸 수 없다. 하나는 파일 경로를 준다")
    seen = {}
    for name, path, _ in outputs:
        if is_stdout(path):
            continue
        check_output_path(path)
        keys = [os.path.normcase(os.path.abspath(path)), _file_id(path)]
        other = next((seen[k] for k in keys if k is not None and k in seen), None)
        if other is not None:
            raise CliError(f"{other}와 {name}이 같은 파일이다: {path}")
        seen.update((k, name) for k in keys if k is not None)
    for _, path, data in sorted(outputs, key=lambda o: is_stdout(o[1])):
        write_output(path, data)


def _file_id(path):
    """이미 있는 파일의 (장치 번호, 파일 번호). 없거나 확인할 수 없으면(os.stat 실패) None.

    파일 번호가 0이면(파일 번호를 주지 않는 파일 시스템) 서로 다른 파일을 같다고 보지 않게 None으로 둔다.
    write_outputs는 두 경로가 모두 None이 아닐 때만 이 값을 비교한다. NTFS의 데이터 스트림은 파일과 같은 값이다.
    """
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return None
    return ("file-id", st.st_dev, st.st_ino) if st.st_ino else None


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
        print_error(f"처리하지 못한 오류: {type(e).__name__}{where}")
        return EXIT_ERROR


class ArgumentParser(argparse.ArgumentParser):
    """인자 오류의 "error: " 줄도 개인정보 후보를 가리고 한 줄로 쓰는 argparse 파서(하위 명령 파서에도 이어진다)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EXIT_ERROR, f"{self.prog}: error: {error_line(message)}\n")
