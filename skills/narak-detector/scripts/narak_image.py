"""이미지 파일(PNG, JPEG)의 입력 기록: 형식, 크기, SHA-256, 개인정보가 될 수 있는 메타데이터의 종류(ADR 0013).

화소는 해석하지 않는다. 읽는 것은 파일 머리의 서명, 크기(가로·세로 픽셀), 메타데이터 자리가 있는지와 EXIF의 일부 태그
번호뿐이다. 메타데이터의 값(좌표, 기기 일련번호, 작성자 이름 등)은 읽지도 돌려주지도 않고 종류만 돌려준다.

형식은 파일 머리의 서명으로 정하고, 확장자는 그 형식의 확장자여야 한다(확장자만 믿지 않고, 다른 형식으로 위장한 파일도
받지 않는다). 길이 필드는 믿지 않는다: 모든 길이와 위치를 파일 범위 안인지 확인하고, EXIF의 IFD는 같은 위치를 두 번
읽지 않으며 읽는 IFD 수와 항목 수(한 EXIF에서 합쳐)에 상한을 둔다. 형식이 틀렸거나, 아래에서 확인하는 구조가 깨진
파일은 ImageError(종료 코드 2의 한 줄 오류)다. 메시지에는 고정된 설명과 경로만 넣고 파일 내용을 싣지 않는다.

확인하는 구조: PNG는 서명, 덩어리마다 길이와 CRC, 첫 덩어리 IHDR(크기), IDAT가 하나 이상, IEND까지. JPEG는 서명과
화상 자료(SOS) 앞의 자리마다 길이, 크기 정보(SOF). JPEG의 화상 자료(SOS 뒤)와 PNG IDAT의 압축 내용은 읽지 않으므로,
그 부분만 잘리거나 깨진 파일은 받는다. EXIF는 태그 번호와 IFD 위치만 보고 값 자체의 범위·유효성은 보지 않는다.
색 프로필(PNG iCCP, JPEG ICC_PROFILE)과 JFXX(APP0) 안쪽은 해석하지 않고 메타데이터로 세지 않는다.
"""

from __future__ import annotations

import hashlib
import re
import struct
import zlib
from pathlib import Path

from narak_cli import CliError, FileReadError, _os_reason

# 받는 크기의 상한(바이트). 썸네일·카드뉴스는 이보다 훨씬 작다. 큰 사진은 필요한 부분만 잘라 줄인 사본을 쓴다(SKILL.md).
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_IMAGES = 999  # input.media의 id가 M001~M999다

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
FORMAT_SUFFIXES = {"png": (".png",), "jpeg": (".jpg", ".jpeg")}
FORMAT_LABELS = {"png": "PNG", "jpeg": "JPEG"}
# 받지 않는 이미지 형식의 서명. 움직이는 이미지(GIF, 애니메이션 WebP·PNG)는 에이전트가 첫 장면만 볼 수 있어 받지 않는다.
OTHER_SIGNATURES = (
    (b"GIF87a", "GIF"), (b"GIF89a", "GIF"), (b"BM", "BMP"), (b"II*\x00", "TIFF"), (b"MM\x00*", "TIFF"),
)
# 위치 인자로 넘기면 --image로 넘기라고 안내하는 확장자(대소문자 무시).
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif", ".avif"}

# 메타데이터 종류와 표시 이름. 값은 적지 않는다. 순서가 출력 순서다.
METADATA_LABELS = {
    "gps": "촬영 위치(EXIF GPS)",
    "device": "기기 정보(제조사, 모델, 일련번호 등)",
    "author": "작성자·저작권자·소유자 이름",
    "datetime": "촬영·수정 시각",
    "comment": "설명·주석 글",
    "xmp": "XMP 메타데이터(내용은 해석하지 않았다. 위치나 작성자가 들어 있을 수 있다)",
    "iptc": "IPTC 메타데이터(내용은 해석하지 않았다)",
    "maker_note": "제조사 고유 자료(MakerNote, 내용은 해석하지 않았다)",
    "exif_unreadable": "읽지 못한 EXIF(그 안의 촬영 위치 등은 확인하지 못했다)",
    "other_block": "해석하지 않은 기타 자료 덩어리",
}

# EXIF 태그 번호 -> 종류. 값은 읽지 않는다(개수가 0인 태그는 건너뛴다).
_EXIF_TAGS = {
    0x010F: "device", 0x0110: "device", 0xA420: "device", 0xA431: "device", 0xA433: "device", 0xA434: "device",
    0xA435: "device", 0xC62F: "device",
    0x013B: "author", 0x8298: "author", 0x9C9D: "author", 0xA430: "author",
    0x0132: "datetime", 0x9003: "datetime", 0x9004: "datetime",
    0x010E: "comment", 0x9286: "comment", 0x9C9B: "comment", 0x9C9C: "comment", 0x9C9E: "comment", 0x9C9F: "comment",
    0x927C: "maker_note", 0x02BC: "xmp", 0x83BB: "iptc",
}
_EXIF_IFD, _GPS_IFD = 0x8769, 0x8825
_MAX_IFDS = 8
_MAX_ENTRIES = 1024

# PNG 글자 덩어리의 키워드 -> 종류. 목록에 없는 키워드는 설명·주석 글로 본다.
_PNG_KEYWORDS = {
    "author": "author", "copyright": "author", "creation time": "datetime", "source": "device",
    "xml:com.adobe.xmp": "xmp", "raw profile type xmp": "xmp", "raw profile type exif": "exif_unreadable",
    "raw profile type app1": "exif_unreadable", "raw profile type iptc": "iptc", "raw profile type 8bim": "iptc",
}
# 개인정보와 관계없는 PNG 표준 덩어리(화소, 색, 투명도, 해상도 등). 그 밖의 덩어리는 "기타 자료 덩어리"로 적는다.
_PNG_PLAIN = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"cHRM", b"gAMA", b"iCCP", b"sBIT", b"sRGB", b"cICP",
              b"mDCV", b"cLLI", b"bKGD", b"hIST", b"pHYs", b"sPLT"}
_PNG_TEXT = {b"tEXt", b"zTXt", b"iTXt"}

# JPEG 표지
_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
_STANDALONE = {0x01} | set(range(0xD0, 0xD8))


class ImageError(CliError, ValueError):
    """형식이 틀리거나 깨진 이미지, 받지 않는 이미지(종료 코드 2)."""


def _fail(path, reason: str) -> ImageError:
    return ImageError(f"이미지 파일을 받을 수 없다: {reason} ({path})")


def read_image_file(path) -> bytes:
    """이미지 파일을 바이트로 읽는다. 크기가 상한을 넘으면 읽기 전에 ImageError, 열 수 없으면 FileReadError."""
    p = Path(path)
    try:
        size = p.stat().st_size
        if p.is_dir():
            raise FileReadError(path, "폴더다")
        if size > MAX_IMAGE_BYTES:
            raise _fail(path, f"{MAX_IMAGE_BYTES // (1024 * 1024)}MiB보다 크다. 필요한 부분만 잘라 줄인 사본을 넘긴다")
        return p.read_bytes()
    except (OSError, ValueError) as e:
        if isinstance(e, CliError):
            raise
        raise FileReadError(path, _os_reason(path, e)) from e


def sniff(data: bytes) -> str | None:
    """서명으로 정한 형식(png, jpeg). 받는 형식이 아니면 None."""
    if data.startswith(PNG_SIGNATURE):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    return None


def _other_format(data: bytes) -> str | None:
    for sig, name in OTHER_SIGNATURES:
        if data.startswith(sig):
            return name
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WebP"
    if data[4:8] == b"ftyp":
        return "HEIF/AVIF"
    return None


def exif_kinds(tiff: bytes) -> set[str]:
    """EXIF(TIFF 구조)에 있는 태그의 종류. 값은 읽지 않는다.

    IFD의 위치·항목 수가 범위를 벗어나거나, 같은 IFD를 다시 가리키거나, 상한을 넘거나, IFD0·다음 IFD 뒤의 다음 IFD
    위치(4바이트)가 잘렸으면 exif_unreadable이다. 태그 값이 가리키는 위치와 값 자체는 확인하지 않는다.
    """
    if len(tiff) < 8 or tiff[:2] not in (b"II", b"MM"):
        return {"exif_unreadable"}
    order = "<" if tiff[:2] == b"II" else ">"
    if struct.unpack(order + "H", tiff[2:4])[0] != 42:
        return {"exif_unreadable"}
    kinds: set[str] = set()
    queue = [(struct.unpack(order + "I", tiff[4:8])[0], "main")]
    seen: set[int] = set()
    entries_read = 0
    while queue:
        offset, which = queue.pop(0)
        if offset == 0 and which == "next":
            continue  # 다음 IFD 없음
        count = None
        if offset not in seen and len(seen) < _MAX_IFDS and 8 <= offset and offset + 2 <= len(tiff):
            seen.add(offset)
            count = struct.unpack(order + "H", tiff[offset:offset + 2])[0]
            end = offset + 2 + 12 * count
            if end > len(tiff) or entries_read + count > _MAX_ENTRIES:
                count = None
        if count is None:
            # 범위 밖, 같은 IFD를 다시 가리킴(고리), 상한 초과. 읽지 못한 GPS 자리는 위치가 있다고 본다(없다고 말하지 않는다).
            kinds.add("exif_unreadable")
            if which == "gps":
                kinds.add("gps")
            continue
        entries_read += count
        gps_tags = 0
        for i in range(count):
            at = offset + 2 + 12 * i
            tag, _type, n = struct.unpack(order + "HHI", tiff[at:at + 8])
            if which == "gps":
                gps_tags += tag != 0  # GPSVersionID(0)만 있으면 위치가 없다
                continue
            if tag == _EXIF_IFD:
                queue.append((struct.unpack(order + "I", tiff[at + 8:at + 12])[0], "exif"))
            elif tag == _GPS_IFD:
                queue.append((struct.unpack(order + "I", tiff[at + 8:at + 12])[0], "gps"))
            elif n and tag in _EXIF_TAGS:
                kinds.add(_EXIF_TAGS[tag])
        if which == "gps" and gps_tags:
            kinds.add("gps")
        if which in ("main", "next"):
            if end + 4 <= len(tiff):
                queue.append((struct.unpack(order + "I", tiff[end:end + 4])[0], "next"))
            else:
                kinds.add("exif_unreadable")  # 다음 IFD 위치가 잘렸다: 뒤에 IFD가 있었는지 확인하지 못했다
    return kinds


def _png(path, data: bytes) -> tuple[int, int, set[str]]:
    pos, kinds = len(PNG_SIGNATURE), set()
    width = height = None
    first = True
    saw_idat = False
    while True:
        if pos + 8 > len(data):
            raise _fail(path, "PNG가 IEND 전에 끝난다(잘린 파일)")
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        if length > len(data) - pos - 12:
            raise _fail(path, "PNG 덩어리의 길이가 파일 범위를 넘는다")
        body = data[pos + 8:pos + 8 + length]
        crc = struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])[0]
        if zlib.crc32(ctype + body) & 0xFFFFFFFF != crc:
            raise _fail(path, "PNG 덩어리의 CRC가 맞지 않는다(깨진 파일)")
        pos += 12 + length
        if first:
            if ctype != b"IHDR" or length != 13:
                raise _fail(path, "PNG의 첫 덩어리가 IHDR가 아니다")
            width, height = struct.unpack(">II", body[:8])
            if not (0 < width < 2**31 and 0 < height < 2**31):
                raise _fail(path, "PNG의 가로·세로 크기가 틀렸다")
            first = False
            continue
        if ctype == b"IEND":
            if not saw_idat:
                raise _fail(path, "PNG에 화상 자료(IDAT)가 없다")
            break
        if ctype == b"IDAT":
            saw_idat = True
        if ctype == b"acTL":
            raise _fail(path, "애니메이션 PNG(APNG)는 받지 않는다. 검토할 장면을 PNG나 JPEG 한 장씩으로 넘긴다")
        if ctype == b"eXIf":
            kinds |= exif_kinds(body)
        elif ctype in _PNG_TEXT:
            keyword = body.split(b"\x00", 1)[0][:79].decode("latin-1").strip().lower()
            kinds.add(_PNG_KEYWORDS.get(keyword, "comment"))
        elif ctype == b"tIME":
            kinds.add("datetime")
        elif ctype not in _PNG_PLAIN:
            kinds.add("other_block")
    if pos < len(data):
        kinds.add("other_block")  # IEND 뒤에 붙은 자료
    return width, height, kinds


def _jpeg(path, data: bytes) -> tuple[int, int, set[str]]:
    pos, kinds = 2, set()
    size = None
    while True:
        if pos >= len(data) or data[pos] != 0xFF:
            raise _fail(path, "JPEG 표지 자리가 틀렸다(깨진 파일)")
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data):
            raise _fail(path, "JPEG가 화상 자료 전에 끝난다(잘린 파일)")
        marker = data[pos]
        pos += 1
        if marker in _STANDALONE:
            continue
        if marker in (0xD8, 0xD9):
            raise _fail(path, "JPEG가 화상 자료 전에 끝난다(잘린 파일)")
        if pos + 2 > len(data):
            raise _fail(path, "JPEG가 화상 자료 전에 끝난다(잘린 파일)")
        length = struct.unpack(">H", data[pos:pos + 2])[0]
        if length < 2 or pos + length > len(data):
            raise _fail(path, "JPEG 자리의 길이가 파일 범위를 넘는다")
        body = data[pos + 2:pos + length]
        pos += length
        if marker == 0xDA:  # 화상 자료 시작. 그 뒤는 읽지 않는다.
            if size is None:
                raise _fail(path, "JPEG에 크기 정보(SOF)가 없다")
            return size[0], size[1], kinds
        if marker in _SOF:
            if len(body) < 5:
                raise _fail(path, "JPEG 크기 정보(SOF)가 짧다")
            height, width = struct.unpack(">HH", body[1:5])
            if not width or not height:
                raise _fail(path, "JPEG의 가로·세로 크기가 0이다")
            size = (width, height)
        elif marker == 0xE1:
            if body.startswith(b"Exif\x00\x00"):
                kinds |= exif_kinds(body[6:])
            elif body.startswith(b"http://ns.adobe.com/xap/1.0/") or body.startswith(b"http://ns.adobe.com/xmp/"):
                kinds.add("xmp")
            else:
                kinds.add("other_block")
        elif marker == 0xED:
            kinds.add("iptc" if body.startswith(b"Photoshop 3.0\x00") else "other_block")
        elif marker == 0xFE:
            kinds.add("comment")
        elif marker == 0xE0:
            if not (body.startswith(b"JFIF\x00") or body.startswith(b"JFXX\x00")):
                kinds.add("other_block")
        elif marker == 0xE2:
            if not body.startswith(b"ICC_PROFILE\x00"):
                kinds.add("other_block")
        elif marker == 0xEE:
            if not body.startswith(b"Adobe"):
                kinds.add("other_block")
        elif 0xE3 <= marker <= 0xEF:
            kinds.add("other_block")


def image_record(data: bytes, path, image_id: str) -> dict:
    """이미지 바이트에서 입력 기록을 만든다. path는 넘긴 경로이고, 기록에는 파일 이름만 적는다(폴더 경로를 남기지 않는다)."""
    name = Path(path).name
    fmt = sniff(data)
    if fmt is None:
        other = _other_format(data)
        if other:
            raise _fail(path, f"{other} 형식은 받지 않는다. PNG나 JPEG로 바꿔 넘긴다")
        raise _fail(path, "PNG나 JPEG 이미지가 아니다(파일 머리의 서명이 없다)")
    suffix = Path(name).suffix.lower()
    if suffix not in FORMAT_SUFFIXES[fmt]:
        raise _fail(path, f"파일 머리는 {FORMAT_LABELS[fmt]}인데 확장자가 {suffix or '(없음)'}다."
                          f" 확장자를 {FORMAT_SUFFIXES[fmt][0]}로 맞춘다")
    width, height, kinds = (_png if fmt == "png" else _jpeg)(path, data)
    return {
        "id": image_id,
        "kind": "image",
        "path": name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "width": width,
        "height": height,
        "format": fmt,
        "size_bytes": len(data),
        "metadata_kinds": [k for k in METADATA_LABELS if k in kinds],
    }


# 계산 단계(스키마의 media[].path)가 받지 않는 파일 이름: 제어 문자와 줄 구분 문자(U+0085, U+2028, U+2029 등).
_BAD_NAME = re.compile("[\u0000-\u001f\u007f-\u009f\u2028\u2029]")


def name_problem(name: str) -> str | None:
    """기록에 적을 파일 이름의 문제. 계산 단계가 거절할 이름을 추출 단계에서 먼저 거절한다."""
    if _BAD_NAME.search(name):
        return "파일 이름에 제어 문자나 줄 구분 문자가 있다. 이름을 바꿔 넘긴다"
    if not name.strip():
        return "파일 이름이 비어 있다"
    return None


def image_id(n: int) -> str:
    return f"M{n:03d}"


def read_images(paths: list[str]) -> list[dict]:
    """--image로 넘긴 파일들의 기록(M001부터). 같은 파일 이름이 두 번 나오면 ImageError(계산 단계가 이름으로 맞춘다)."""
    if len(paths) > MAX_IMAGES:
        raise ImageError(f"이미지는 {MAX_IMAGES}장까지 넘길 수 있다")
    names = [Path(p).name for p in paths]
    for p, name in zip(paths, names):
        problem = name_problem(name)
        if problem:
            raise _fail(p, problem)
        if names.count(name) > 1:
            raise _fail(p, f"같은 파일 이름({name})의 이미지를 두 번 넘겼다. 이름을 서로 다르게 한다")
    return [image_record(read_image_file(p), p, image_id(i)) for i, p in enumerate(paths, start=1)]


def metadata_text(kinds: list[str]) -> str:
    return ", ".join(METADATA_LABELS[k] for k in kinds)
