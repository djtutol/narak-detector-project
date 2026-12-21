"""영상에서 뽑은 모음 사진(contact sheet) 폴더의 입력 기록(ADR 0018).

사용자가 SKILL.md의 ffmpeg 명령으로 만든 폴더를 읽는다. 폴더에는 모음 사진(qrsheet_001.jpg부터, 장면 16개를 4x4로 붙인
JPEG), 장면마다의 시각과 간격 기록(times.txt, ffmpeg metadata 필터의 출력), 영상 길이(duration.txt, ffprobe의 출력)가 있다.
이 모듈은 영상을 열거나 풀지 않고 ffmpeg 같은 프로그램도 부르지 않는다. 영상 파일은 SHA-256과 크기만 잰다(조금씩 읽는다).
모음 사진의 화소는 해석하지 않고 narak_image의 이미지 기록(형식, 크기, 해시, 메타데이터 종류)만 만든다.

장면 시각은 times.txt의 값(밀리초로 반올림)이다. 장면 번호로 시각을 계산하지 않는다. ffmpeg가 고른 장면의 시각은 간격의
배수가 아닐 수 있다(원본의 프레임 시각을 따른다).
틀린 폴더는 VideoSheetError(종료 코드 2의 한 줄 오류)다. 메시지에는 고정된 설명과 줄 번호, 파일 이름만 넣는다.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from narak_cli import CliError, FileReadError, _os_reason
from narak_image import MAX_IMAGES, image_id, image_record, read_image_file

SHEET_PATTERN = re.compile(r"qrsheet_([0-9]{3,4})\.jpg")
# 모음 사진으로 알아보는 이름의 범위(대소문자 무시): ffmpeg가 만든 이름, 확장자 .jpeg·.jpe, 운영체제가 복사본에 붙이는 꼬리
# (Windows " (1)", " - 복사본", " - Copy", macOS " copy", " copy 2"). 이름을 마음대로 바꾼 것은 알아보지 못한다(ADR 0018 결정 2).
SHEET_NAME_LIKE = re.compile(r"qrsheet_[0-9]{3,4}(?: ?\([0-9]+\)| - (?:copy|복사본)(?: \([0-9]+\))?| copy(?: [0-9]+)?)?"
                             r"\.(?:jpg|jpeg|jpe)", re.IGNORECASE)
TIMES_FILE = "times.txt"
DURATION_FILE = "duration.txt"
INTERVAL_KEY = "qr_interval"
GRID = 4
CELLS = GRID * GRID
MAX_SHEETS = MAX_IMAGES - 1  # 영상이 M001, 모음 사진이 M002부터다
MAX_TEXT_BYTES = 4 * 1024 * 1024
# 간격 기록의 범위(초). ffmpeg 명령의 select 기준은 간격보다 1ms 작게 준다.
MIN_INTERVAL, MAX_INTERVAL = 0.05, 60.0
GAP_SLACK_MS = 2
GAP_FACTOR = 2  # 장면 사이가 간격의 이 배수보다 길면 장면을 뽑지 않은 빈 구간이다(calculate_status.sampling_gaps)

_FRAME_LINE = re.compile(r"frame:\s*([0-9]+)\s+pts:\s*-?[0-9]+\s+pts_time:\s*([0-9]+(?:\.[0-9]+)?)")
_INTERVAL_LINE = re.compile(re.escape(INTERVAL_KEY) + r"=([0-9]+(?:\.[0-9]+)?)")
_DURATION = re.compile(r"([0-9]+(?:\.[0-9]+)?)")


class VideoSheetError(CliError, ValueError):
    """모음 사진 폴더를 받을 수 없다(종료 코드 2)."""


def _fail(where, reason: str) -> VideoSheetError:
    return VideoSheetError(f"영상 모음 사진 폴더를 받을 수 없다: {reason} ({where})")


def stamp_text(ms: int) -> str:
    """장면 시각 표시. 모음 사진에 찍힌 형식(ffmpeg drawtext의 %{pts:hms}, HH:MM:SS.mmm)과 같다."""
    h, rest = divmod(ms, 3_600_000)
    m, rest = divmod(rest, 60_000)
    sec, milli = divmod(rest, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d}.{milli:03d}"


ONE_VIDEO = "--video와 --video-sheets는 한 번씩만 준다. 한 번에 영상 하나를 검사하므로 여러 영상은 영상마다 나눠 실행한다"


def single_video_args(*values: list | None) -> bool:
    """--video, --video-sheets(argparse append)가 각각 한 번 이하인가. 두 번 이상이면 앞의 영상이 조용히 빠지지 않게 거절한다."""
    return all(v is None or len(v) <= 1 for v in values)


def is_sheet_name(name: str) -> bool:
    """파일 이름이 SKILL.md의 ffmpeg 명령이 만드는 모음 사진의 이름이거나 그 복사본의 이름인가(SHEET_NAME_LIKE)."""
    return SHEET_NAME_LIKE.fullmatch(Path(name).name) is not None


def to_ms(seconds: str) -> int:
    """소수 초 문자열을 밀리초 정수로 반올림한다(부동소수 없이)."""
    whole, _, frac = seconds.partition(".")
    frac = (frac + "0000")[:4]
    ms = int(whole) * 1000 + int(frac[:3])
    return ms + (1 if int(frac[3]) >= 5 else 0)


def parse_times(text: str, where) -> tuple[list[int], int]:
    """times.txt(ffmpeg metadata=mode=print의 출력)에서 (장면 시각 목록(밀리초), 간격(밀리초)).

    장면마다 "frame:N pts:P pts_time:T" 줄과 그 뒤의 "qr_interval=V" 줄이 있어야 한다. N은 0부터 하나씩 늘고, T는 늘어나며,
    V는 모든 장면에서 같다. 장면 사이는 간격보다 짧지 않다(ffmpeg 명령의 select가 그렇게 고른다).
    """
    times, intervals, pending = [], [], None
    for no, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        m = _FRAME_LINE.fullmatch(line)
        if m:
            if pending is not None:
                raise _fail(where, f"{pending}번째 줄의 장면에 간격 기록({INTERVAL_KEY}=)이 없다."
                                   " 안내한 ffmpeg 명령으로 다시 만든다")
            if int(m.group(1)) != len(times):
                raise _fail(where, f"{no}번째 줄: 장면 번호가 0부터 차례대로가 아니다")
            t = to_ms(m.group(2))
            if times and t <= times[-1]:
                raise _fail(where, f"{no}번째 줄: 장면 시각이 앞 장면보다 늦지 않다")
            times.append(t)
            pending = no
            continue
        m = _INTERVAL_LINE.fullmatch(line)
        if m and pending is not None:
            intervals.append(m.group(1))
            pending = None
            continue
        raise _fail(where, f"{no}번째 줄: ffmpeg metadata 필터의 출력 형식이 아니다")
    if pending is not None:
        raise _fail(where, f"{pending}번째 줄의 장면에 간격 기록({INTERVAL_KEY}=)이 없다. 안내한 ffmpeg 명령으로 다시 만든다")
    if not times:
        raise _fail(where, "장면 시각이 하나도 없다")
    if len(set(intervals)) != 1:
        raise _fail(where, "장면마다 간격 기록이 다르다. 한 번의 ffmpeg 명령으로 만든 폴더를 넘긴다")
    interval = to_ms(intervals[0])
    if not MIN_INTERVAL * 1000 <= interval <= MAX_INTERVAL * 1000:
        raise _fail(where, f"간격 기록이 {MIN_INTERVAL}초에서 {MAX_INTERVAL:g}초 사이가 아니다")
    if any(b - a < interval - GAP_SLACK_MS for a, b in zip(times, times[1:])):
        raise _fail(where, "장면 사이가 간격 기록보다 짧다. select의 기준과 간격 기록을 같은 값으로 준 명령인지 확인한다")
    return times, interval


def parse_duration(text: str, where) -> int:
    """duration.txt(ffprobe -show_entries format=duration -of csv=p=0의 출력)에서 영상 길이(밀리초)."""
    m = _DURATION.fullmatch(text.strip())
    if not m or to_ms(m.group(1)) <= 0:
        raise _fail(where, "영상 길이(초)가 아니다. 안내한 ffprobe 명령으로 다시 만든다")
    return to_ms(m.group(1))


def _read_text(path: Path) -> str:
    try:
        if path.stat().st_size > MAX_TEXT_BYTES:
            raise _fail(path, "기록 파일이 너무 크다")
        raw = path.read_bytes()
    except FileNotFoundError as e:
        raise _fail(path, "파일이 없다. 안내한 ffmpeg·ffprobe 명령을 그 폴더에서 다시 실행한다") from e
    except (OSError, ValueError) as e:
        if isinstance(e, CliError):
            raise
        raise FileReadError(path, _os_reason(path, e)) from e
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise _fail(path, "UTF-8 글이 아니다") from e


def hash_video(path) -> tuple[str, int]:
    """영상 파일의 (SHA-256, 크기). 내용은 풀지 않고 1MiB씩 읽는다. 열 수 없으면 FileReadError."""
    p = Path(path)
    digest, size = hashlib.sha256(), 0
    try:
        if p.is_dir():
            raise FileReadError(path, "폴더다")
        with p.open("rb") as f:
            while chunk := f.read(1024 * 1024):
                digest.update(chunk)
                size += len(chunk)
    except (OSError, ValueError) as e:
        if isinstance(e, CliError):
            raise
        raise FileReadError(path, _os_reason(path, e)) from e
    if size == 0:
        raise FileReadError(path, "빈 파일이다")
    return digest.hexdigest(), size


def scan_folder(folder) -> dict:
    """모음 사진 폴더를 읽는다: {"times_ms", "interval_ms", "duration_ms", "sheets": {번호: 경로}, "expected": 장 수}.

    모음 사진은 이름(qrsheet_번호.jpg)으로 찾고 번호는 1부터다. 장 수는 장면 수를 16으로 나눠 올린 값이다. 그 범위 밖의
    번호는 다른 실행의 사진이라 오류이고, 범위 안에서 빠진 번호는 오류가 아니라 기록에 남긴다(build_records).
    """
    d = Path(folder)
    try:
        if not d.is_dir():
            raise _fail(folder, "폴더가 아니다. ffmpeg 명령을 실행한 폴더를 넘긴다")
        names = sorted(p.name for p in d.iterdir())
    except OSError as e:
        raise FileReadError(folder, _os_reason(folder, e)) from e
    times, interval = parse_times(_read_text(d / TIMES_FILE), TIMES_FILE)
    duration = parse_duration(_read_text(d / DURATION_FILE), DURATION_FILE)
    if times[-1] > duration:
        raise _fail(TIMES_FILE, "마지막 장면 시각이 영상 길이(duration.txt)보다 늦다. 같은 영상으로 만든 두 파일인지 확인한다")
    expected = -(-len(times) // CELLS)
    if expected > MAX_SHEETS:
        raise _fail(folder, f"모음 사진이 {MAX_SHEETS}장을 넘는다. 간격을 늘리거나 영상을 나눠 만든다")
    sheets = {}
    for name in names:
        m = SHEET_PATTERN.fullmatch(name)
        if m is None:
            if is_sheet_name(name):
                raise _fail(name, "모음 사진 이름은 소문자 qrsheet_번호.jpg다. 복사본이나 이름을 바꾼 사진이 섞였으면 빈 폴더에서"
                                  " 다시 만든다")
            continue
        number = int(m.group(1))
        if not 1 <= number <= expected or name != f"qrsheet_{number:03d}.jpg":
            raise _fail(name, f"장면 {len(times)}개의 모음 사진은 qrsheet_001.jpg부터 {expected}장이다. 다른 실행의 사진이"
                              " 섞였으면 빈 폴더에서 다시 만든다")
        sheets[number] = d / name
    if not sheets:
        raise _fail(folder, "모음 사진(qrsheet_001.jpg 등)이 없다")
    return {"times_ms": times, "interval_ms": interval, "duration_ms": duration, "sheets": sheets, "expected": expected}


def sheet_times(times: list[int], number: int) -> list[int]:
    return times[(number - 1) * CELLS:number * CELLS]


def sampling_record(scan: dict) -> dict:
    times = scan["times_ms"]
    gaps = [b - a for a, b in zip(times, times[1:])]
    return {
        "interval_ms": scan["interval_ms"],
        "frames": len(times),
        "sheets": scan["expected"],
        "first_ms": times[0],
        "last_ms": times[-1],
        "max_gap_ms": max(gaps) if gaps else 0,
        "missing_sheets": [n for n in range(1, scan["expected"] + 1) if n not in scan["sheets"]],
    }


def sheet_record(data: bytes, path, number: int, sheet_id: str, times: list[int]) -> dict:
    """모음 사진 한 장의 기록: 이미지 기록(narak_image.image_record)에 영상과의 연결(video_sheet)을 더한다."""
    rec = image_record(data, path, sheet_id)
    if rec["format"] != "jpeg" or rec["width"] % GRID or rec["height"] % GRID:
        raise _fail(Path(path).name, "4x4로 붙인 JPEG 모음 사진이 아니다. 안내한 ffmpeg 명령으로 다시 만든다")
    rec["video_sheet"] = {"video_id": "M001", "number": number, "times_ms": sheet_times(times, number)}
    return rec


def build_records(scan: dict, video_name: str, video_sha256: str, video_size: int) -> tuple[dict, list[dict]]:
    """(영상 기록, 모음 사진 기록 목록). 영상은 M001, 모음 사진은 있는 번호 순서로 M002부터다."""
    video = {
        "id": "M001",
        "kind": "video",
        "path": Path(video_name).name,
        "sha256": video_sha256,
        "size_bytes": video_size,
        "duration_ms": scan["duration_ms"],
        "sampling": sampling_record(scan),
    }
    sheets, size = [], None
    for i, number in enumerate(sorted(scan["sheets"]), start=2):
        path = scan["sheets"][number]
        rec = sheet_record(read_image_file(path), path, number, image_id(i), scan["times_ms"])
        if size is None:
            size = (rec["width"], rec["height"])
        elif (rec["width"], rec["height"]) != size:
            raise _fail(path.name, "모음 사진의 크기가 서로 다르다. 한 번의 ffmpeg 명령으로 만든 폴더를 넘긴다")
        sheets.append(rec)
    return video, sheets


def read_video_sheets(folder, video_path) -> tuple[dict, list[dict]]:
    """--video-sheets와 --video로 넘긴 폴더와 영상의 기록(extract_content.py)."""
    scan = scan_folder(folder)
    sha, size = hash_video(video_path)
    return build_records(scan, Path(video_path).name, sha, size)
