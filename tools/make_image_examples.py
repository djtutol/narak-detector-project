"""이미지 입력의 합성 예시 네 장을 만든다(이슈 #46, ADR 0013, 0017, 0019). 표준 라이브러리만 쓴다.

사용:
    python tools/make_image_examples.py skills/narak-detector/examples

- image-card.png: 글자가 든 카드(480x270, 16색 팔레트 PNG). 글자는 이 파일의 5x7 점 글꼴로 그린다. 메타데이터 덩어리는 없다.
- image-photo.jpg: 사진 역할의 그림(320x240, JPEG). 사람 모양(머리와 몸통), 자동차와 글자 없는 번호판 자리, 해를 도형으로
  그린다. 실제 사람, 실제 번호판, 실제 사진이 아니다. EXIF에 꾸며낸 기기 이름, 촬영 시각, 0에 가까운 꾸며낸 촬영 위치를 넣는다
  (메타데이터 감지의 예시).
- image-qr.png: QR 코드가 든 가게 사진 역할의 그림(480x340, 16색 팔레트 PNG). 왼쪽은 가게가 만든 포스터의 홈페이지 QR 코드,
  오른쪽 위는 탁자에 놓인 입장권의 QR 코드, 오른쪽 아래는 QR 코드가 아닌 체크무늬다. 두 QR 코드는 실제로 스캔되고 담긴 값은
  문서용 예시 주소(https://example.com/, https://example.com/ticket/demo)다. QR 코드의 점 배열은 저장소 밖의 도구로 만들어
  아래 상수로 옮겼다(이 파일은 QR 코드를 만들지 않는다).
- image-cover.png: 음악 앱 화면을 캡처한 그림(270x480, 16색 팔레트 PNG). 가운데에 앨범 표지 역할의 그림(도형과 지어낸 제목
  SAMPLE COVER)이 크게 보이고, 아래에 재생 막대와 버튼이 있다. 실제 앨범, 실제 앱, 실제 화면이 아니다(남의 저작물 확인의 예시).

같은 명령은 어느 환경에서나 같은 바이트를 만든다: PNG는 압축하지 않은 deflate 블록(zlib 판에 따라 압축 결과가 달라지지
않게), JPEG는 8x8 블록마다 평균 색 하나(DC 계수)만 담는 최소 부호화기다(tests/test_image.py가 다시 만들어 비교한다).
"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

GLYPHS = {
    "A": ".###.|#...#|#...#|#####|#...#|#...#|#...#", "B": "####.|#...#|#...#|####.|#...#|#...#|####.",
    "C": ".###.|#...#|#....|#....|#....|#...#|.###.", "D": "####.|#...#|#...#|#...#|#...#|#...#|####.",
    "E": "#####|#....|#....|####.|#....|#....|#####", "F": "#####|#....|#....|####.|#....|#....|#....",
    "G": ".###.|#...#|#....|#.###|#...#|#...#|.####", "H": "#...#|#...#|#...#|#####|#...#|#...#|#...#",
    "I": ".###.|..#..|..#..|..#..|..#..|..#..|.###.", "M": "#...#|##.##|#.#.#|#.#.#|#...#|#...#|#...#",
    "P": "####.|#...#|#...#|####.|#....|#....|#....", "T": "#####|..#..|..#..|..#..|..#..|..#..|..#..",
    "K": "#...#|#..#.|#.#..|##...|#.#..|#..#.|#...#", "L": "#....|#....|#....|#....|#....|#....|#####",
    "N": "#...#|##..#|#.#.#|#..##|#...#|#...#|#...#", "O": ".###.|#...#|#...#|#...#|#...#|#...#|.###.",
    "R": "####.|#...#|#...#|####.|#.#..|#..#.|#...#", "V": "#...#|#...#|#...#|#...#|#...#|.#.#.|..#..",
    "W": "#...#|#...#|#...#|#.#.#|#.#.#|#.#.#|.#.#.", "0": ".###.|#...#|#..##|#.#.#|##..#|#...#|.###.",
    "1": "..#..|.##..|..#..|..#..|..#..|..#..|.###.", "2": ".###.|#...#|....#|...#.|..#..|.#...|#####",
    "3": "#####|...#.|..#..|...#.|....#|#...#|.###.", "4": "...#.|..##.|.#.#.|#..#.|#####|...#.|...#.",
    "5": "#####|#....|####.|....#|....#|#...#|.###.", "6": "..##.|.#...|#....|####.|#...#|#...#|.###.",
    "7": "#####|....#|...#.|..#..|.#...|.#...|.#...", "8": ".###.|#...#|#...#|.###.|#...#|#...#|.###.",
    "-": ".....|.....|.....|#####|.....|.....|.....", " ": ".....|.....|.....|.....|.....|.....|.....",
    "Y": "#...#|#...#|.#.#.|..#..|..#..|..#..|..#..", "S": ".####|#....|#....|.###.|....#|....#|####.",
}
# QR 코드(버전 2, 25x25, 오류 정정 L)의 점 배열. 한 행이 16진수 하나이고 위 비트가 왼쪽 점이다(1이 검은 점).
QR_SIZE = 25
QR_HOME = ("1fd897f 1040941 1753f5d 175ae5d 175ef5d 1049d41 1fd557f 000a300 1e5039d 15a88a2 1ec09f0 1b13c0c 14da2d7"
           " 0f96ff1 0c59516 1509bf1 064e3ff 001d915 1fcf157 104d312 17479fa 1751edf 175b8d6 10582d4 1fd14ff")
QR_TICKET = ("1fd447f 1044141 1748d5d 174995d 1740d5d 104b541 1fd557f 0014b00 1b4d141 01aefbe 1e66bb9 033c4ef 06f9361"
             " 1503b12 1cedf5f 15184ed 13de9f6 001c916 1fc2d51 104cb12 17557f2 17565c3 1746e9f 1051637 1fdd149")
CARD_LINES = ["NEW BREAD", "0 KCAL FOREVER", "CALL 010-1234-5678"]


def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def _stored_zlib(data: bytes) -> bytes:
    """압축하지 않은 deflate 블록으로 된 zlib 스트림(어느 zlib 판에서나 같은 바이트)."""
    out = bytearray(b"\x78\x01")
    for i in range(0, max(len(data), 1), 65535):
        block = data[i:i + 65535]
        final = 1 if i + 65535 >= len(data) else 0
        out += bytes([final]) + struct.pack("<HH", len(block), len(block) ^ 0xFFFF) + block
    return bytes(out + struct.pack(">I", zlib.adler32(data) & 0xFFFFFFFF))


def card_png() -> bytes:
    width, height, scale = 480, 270, 4
    palette = [(250, 244, 230), (60, 40, 30), (230, 140, 40), (255, 255, 255)]
    pixels = [[0] * width for _ in range(height)]
    for y in range(0, 40):
        for x in range(width):
            pixels[y][x] = 2
    for y in range(height - 24, height):
        for x in range(width):
            pixels[y][x] = 2
    top = 64
    for line in CARD_LINES:
        left = 24
        for ch in line:
            rows = GLYPHS[ch].split("|")
            for gy, row in enumerate(rows):
                for gx, on in enumerate(row):
                    if on == "#":
                        for dy in range(scale):
                            for dx in range(scale):
                                pixels[top + gy * scale + dy][left + gx * scale + dx] = 1
            left += 6 * scale
        top += 7 * scale + 24
    raw = bytearray()
    for row in pixels:
        raw.append(0)  # 필터 없음
        for x in range(0, width, 2):
            raw.append(row[x] << 4 | row[x + 1])
    ihdr = struct.pack(">IIBBBBB", width, height, 4, 3, 0, 0, 0)
    plte = b"".join(bytes(c) for c in palette)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"PLTE", plte)
            + _chunk(b"IDAT", _stored_zlib(bytes(raw))) + _chunk(b"IEND", b""))


def qr_png() -> bytes:
    width, height, module = 480, 340, 4
    palette = [(170, 125, 85), (45, 35, 30), (255, 244, 214), (255, 255, 255), (200, 70, 60), (150, 108, 72)]
    pixels = [[0] * width for _ in range(height)]

    def rect(x: int, y: int, w: int, h: int, color: int) -> None:
        for yy in range(y, y + h):
            pixels[yy][x:x + w] = [color] * w

    def text(line: str, left: int, top: int, scale: int, color: int) -> None:
        for ch in line:
            for gy, row in enumerate(GLYPHS[ch].split("|")):
                for gx, on in enumerate(row):
                    if on == "#":
                        rect(left + gx * scale, top + gy * scale, scale, scale, color)
            left += 6 * scale

    def qr(rows: str, left: int, top: int) -> None:
        """조용한 여백 4칸을 포함한 QR 코드. 한 변은 (25 + 8) * 4 = 132픽셀이다."""
        rect(left, top, (QR_SIZE + 8) * module, (QR_SIZE + 8) * module, 3)
        for y, row in enumerate(int(r, 16) for r in rows.split()):
            for x in range(QR_SIZE):
                if row >> (QR_SIZE - 1 - x) & 1:
                    rect(left + (x + 4) * module, top + (y + 4) * module, module, module, 1)

    for y in range(0, height, 40):
        rect(0, y, width, 2, 5)  # 나무 탁자의 결
    rect(20, 20, 210, 300, 2)  # 가게가 만든 포스터
    rect(20, 20, 210, 14, 4)
    text("NEW BREAD", 36, 56, 3, 1)
    text("HOME PAGE", 36, 96, 3, 1)
    qr(QR_HOME, 59, 150)
    rect(256, 30, 204, 190, 3)  # 탁자에 놓인 입장권
    rect(256, 30, 204, 34, 4)
    text("TICKET", 304, 37, 3, 3)
    qr(QR_TICKET, 292, 76)
    for j in range(5):  # QR 코드가 아닌 체크무늬(깔개)
        for i in range(12):
            rect(262 + i * 16, 240 + j * 16, 16, 16, 1 if (i + j) % 2 else 3)
    raw = bytearray()
    for row in pixels:
        raw.append(0)  # 필터 없음
        for x in range(0, width, 2):
            raw.append(row[x] << 4 | row[x + 1])
    ihdr = struct.pack(">IIBBBBB", width, height, 4, 3, 0, 0, 0)
    plte = b"".join(bytes(c) for c in palette)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"PLTE", plte)
            + _chunk(b"IDAT", _stored_zlib(bytes(raw))) + _chunk(b"IEND", b""))


def cover_png() -> bytes:
    """음악 앱 화면 캡처 역할의 그림. 표지는 지어낸 도형과 제목이다."""
    width, height = 270, 480
    palette = [(18, 18, 24), (240, 240, 245), (120, 120, 135), (40, 70, 140), (235, 170, 60), (200, 60, 90),
               (60, 160, 150), (250, 230, 200)]
    pixels = [[0] * width for _ in range(height)]

    def rect(x: int, y: int, w: int, h: int, color: int) -> None:
        for yy in range(y, y + h):
            pixels[yy][x:x + w] = [color] * w

    def disc(cx: int, cy: int, r: int, color: int) -> None:
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                if (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r:
                    pixels[yy][xx] = color

    def text(line: str, left: int, top: int, scale: int, color: int) -> None:
        for ch in line:
            for gy, row in enumerate(GLYPHS[ch].split("|")):
                for gx, on in enumerate(row):
                    if on == "#":
                        rect(left + gx * scale, top + gy * scale, scale, scale, color)
            left += 6 * scale

    rect(0, 0, width, 18, 0)  # 상태 막대
    rect(230, 6, 24, 8, 1)
    text("NOW PLAYING", 69, 34, 2, 2)
    # 앨범 표지 역할의 그림(x 35, y 70, 200x200): 바탕, 해 모양 원, 물결 띠, 제목
    rect(35, 70, 200, 200, 3)
    disc(135, 150, 52, 4)
    disc(135, 150, 30, 5)
    for i in range(4):
        rect(35, 205 + i * 10, 200, 5, 6 if i % 2 == 0 else 7)
    text("SAMPLE COVER", 64, 248, 2, 1)
    text("TRACK 01", 87, 296, 2, 1)
    rect(30, 340, 210, 4, 2)  # 재생 막대
    rect(30, 340, 80, 4, 1)
    disc(110, 342, 6, 1)
    for cx in (75, 195):  # 이전·다음 버튼
        rect(cx - 10, 392, 20, 16, 2)
    disc(135, 400, 22, 1)  # 재생 버튼
    rect(128, 389, 5, 22, 0)
    rect(138, 389, 5, 22, 0)
    raw = bytearray()
    for row in pixels:
        raw.append(0)  # 필터 없음
        for x in range(0, width, 2):
            raw.append(row[x] << 4 | row[x + 1])
    ihdr = struct.pack(">IIBBBBB", width, height, 4, 3, 0, 0, 0)
    plte = b"".join(bytes(c) for c in palette)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"PLTE", plte)
            + _chunk(b"IDAT", _stored_zlib(bytes(raw))) + _chunk(b"IEND", b""))


def photo_rgb(width: int, height: int):
    """사진 역할의 그림: 하늘, 땅, 해, 사람 모양, 자동차와 글자 없는 번호판 자리."""
    def color(x: int, y: int) -> tuple[int, int, int]:
        if (x - 270) ** 2 + (y - 40) ** 2 <= 18 ** 2:
            return (250, 220, 80)  # 해
        if (x - 70) ** 2 + (y - 100) ** 2 <= 16 ** 2:
            return (200, 160, 130)  # 머리(얼굴 자리)
        if 56 <= x < 84 and 116 <= y < 176:
            return (60, 80, 160)  # 몸통
        if 168 <= x < 296 and 136 <= y < 184:
            if 216 <= x < 264 and 160 <= y < 176:
                return (240, 240, 240)  # 번호판 자리(글자 없음)
            return (200, 40, 40)  # 자동차
        if 184 <= x < 280 and 112 <= y < 136:
            return (170, 210, 240)  # 창
        if ((x - 192) ** 2 + (y - 188) ** 2 <= 12 ** 2) or ((x - 272) ** 2 + (y - 188) ** 2 <= 12 ** 2):
            return (30, 30, 30)  # 바퀴
        return (135, 190, 235) if y < 152 else (90, 160, 80)
    return color


def _huffman_codes(bits: list[int], values: list[int]) -> dict[int, tuple[int, int]]:
    codes, code, k = {}, 0, 0
    for length, count in enumerate(bits, start=1):
        for _ in range(count):
            codes[values[k]] = (code, length)
            code += 1
            k += 1
        code <<= 1
    return codes


DC_BITS = [0, 1, 5, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0]
DC_VALUES = list(range(12))
AC_BITS = [1] + [0] * 15  # 기호 하나(EOB)만 있는 표: 모든 블록의 교류 계수는 0이다
AC_VALUES = [0x00]


def _segment(marker: int, body: bytes) -> bytes:
    return struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body


def _exif() -> bytes:
    """꾸며낸 EXIF: 기기 이름, 촬영 시각, 0에 가까운 촬영 위치. 큰 엔디언(MM)."""
    def entry(tag: int, typ: int, count: int, value: bytes) -> bytes:
        return struct.pack(">HHI", tag, typ, count) + value.ljust(4, b"\x00")

    make, model, when = b"EXAMPLE\x00", b"SYNTH-1\x00", b"2026:12:01 10:00:00\x00"
    ifd0_at = 8
    ifd0_size = 2 + 12 * 4 + 4
    data_at = ifd0_at + ifd0_size
    make_at, model_at = data_at, data_at + len(make)
    when_at = model_at + len(model)
    gps_at = when_at + len(when)
    gps_size = 2 + 12 * 5 + 4
    rational_at = gps_at + gps_size
    ifd0 = (struct.pack(">H", 4)
            + entry(0x010F, 2, len(make), struct.pack(">I", make_at))
            + entry(0x0110, 2, len(model), struct.pack(">I", model_at))
            + entry(0x0132, 2, len(when), struct.pack(">I", when_at))
            + entry(0x8825, 4, 1, struct.pack(">I", gps_at))
            + struct.pack(">I", 0))
    lat = struct.pack(">IIIIII", 0, 1, 0, 1, 1, 100)  # 0도 0분 0.01초(꾸며낸 값)
    gps = (struct.pack(">H", 5)
           + entry(0x0000, 1, 4, b"\x02\x03\x00\x00")
           + entry(0x0001, 2, 2, b"N\x00")
           + entry(0x0002, 5, 3, struct.pack(">I", rational_at))
           + entry(0x0003, 2, 2, b"E\x00")
           + entry(0x0004, 5, 3, struct.pack(">I", rational_at + len(lat)))
           + struct.pack(">I", 0))
    tiff = b"MM\x00\x2a" + struct.pack(">I", ifd0_at) + ifd0 + make + model + when + gps + lat + lat
    return b"Exif\x00\x00" + tiff


def photo_jpeg() -> bytes:
    width, height = 320, 240
    color = photo_rgb(width, height)
    dc_codes, ac_codes = _huffman_codes(DC_BITS, DC_VALUES), _huffman_codes(AC_BITS, AC_VALUES)
    out_bits: list[tuple[int, int]] = []
    previous = [0, 0, 0]
    for by in range(0, height, 8):
        for bx in range(0, width, 8):
            sums = [0.0, 0.0, 0.0]
            for y in range(by, by + 8):
                for x in range(bx, bx + 8):
                    r, g, b = color(x, y)
                    sums[0] += 0.299 * r + 0.587 * g + 0.114 * b
                    sums[1] += 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
                    sums[2] += 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
            for c in range(3):
                level = int(round(sums[c] / 64)) - 128  # 양자화 값 8로 나눈 DC 계수 = 블록 평균 - 128
                diff, previous[c] = level - previous[c], level
                size = abs(diff).bit_length()
                out_bits.append(dc_codes[size])
                if size:
                    out_bits.append((diff if diff > 0 else diff + (1 << size) - 1, size))
                out_bits.append(ac_codes[0x00])
    scan = bytearray()
    acc, n = 0, 0
    for value, length in out_bits:
        acc, n = (acc << length) | value, n + length
        while n >= 8:
            n -= 8
            byte = (acc >> n) & 0xFF
            scan.append(byte)
            if byte == 0xFF:
                scan.append(0x00)
    if n:
        byte = ((acc << (8 - n)) | ((1 << (8 - n)) - 1)) & 0xFF
        scan.append(byte)
        if byte == 0xFF:
            scan.append(0x00)
    dht = (bytes([0x00]) + bytes(DC_BITS) + bytes(DC_VALUES) + bytes([0x10]) + bytes(AC_BITS) + bytes(AC_VALUES))
    sof = struct.pack(">BHHB", 8, height, width, 3) + bytes([1, 0x11, 0, 2, 0x11, 0, 3, 0x11, 0])
    sos = bytes([3, 1, 0x00, 2, 0x00, 3, 0x00, 0, 63, 0])
    return (b"\xff\xd8" + _segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
            + _segment(0xE1, _exif()) + _segment(0xDB, bytes([0]) + bytes([8] * 64))
            + _segment(0xC0, sof) + _segment(0xC4, dht) + _segment(0xDA, sos) + bytes(scan) + b"\xff\xd9")


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("사용: python tools/make_image_examples.py <출력 폴더>", file=sys.stderr)
        return 2
    out = Path(argv[0])
    (out / "image-card.png").write_bytes(card_png())
    (out / "image-photo.jpg").write_bytes(photo_jpeg())
    (out / "image-qr.png").write_bytes(qr_png())
    (out / "image-cover.png").write_bytes(cover_png())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
