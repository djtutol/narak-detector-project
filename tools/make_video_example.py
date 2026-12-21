"""영상 속 QR 코드 확인의 합성 예시(ADR 0018)를 만든다. 개발용 도구이고 스킬과 테스트는 이 파일을 쓰지 않는다.

사용(저장소 루트에서, ffmpeg와 ffprobe가 있는 폴더와 글꼴 파일을 준다):
    python tools/make_video_example.py skills/narak-detector/examples FFMPEG_DIR FONT_FILE

1. 표준 라이브러리로 6초짜리 합성 영상(640x360, 초당 25장, 소리 없음)의 화면을 그려 ffmpeg에 넘겨 임시 폴더에 영상을 만든다.
   가게 소개 화면 역할의 그림이고, 2.0초부터 3.4초 앞까지 탁자에 놓인 입장권이 나온다. 입장권의 QR 코드는
   tools/make_image_examples.py의 QR_TICKET(문서용 예시 주소 https://example.com/ticket/demo)이다. 실제 사람, 실제 가게,
   실제로 쓰이는 QR 코드가 아니다.
2. SKILL.md의 ffmpeg 명령(0.2초 간격)과 ffprobe 명령으로 모음 사진 폴더 video-qr-sheets/를 만든다.
3. 스킬 폴더에서 extract_content.py --video --video-sheets로 video-qr.extract.json을 다시 만든다.

영상 파일은 저장소에 넣지 않는다(임시 폴더에서 지운다). 모음 사진의 바이트는 ffmpeg 판에 따라 달라질 수 있어 테스트가
다시 만들어 비교하지 않는다. 이 예시의 초안(video-qr.draft.json)은 사람이 쓴 것이고, 다시 만든 모음 사진의 해시가 바뀌면
초안의 input.media도 새 추출본대로 고친다.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_image_examples import GLYPHS, QR_SIZE, QR_TICKET  # noqa: E402

WIDTH, HEIGHT, FPS, SECONDS = 640, 360, 25, 6
QR_FROM, QR_TO = 2.0, 3.4  # 입장권이 보이는 구간(초). 끝은 들지 않는다.
MODULE = 4


def frame(t: float) -> bytes:
    """t초의 화면(RGB 24비트)."""
    rows = [bytearray(bytes((236, 214, 170)) * WIDTH) for _ in range(HEIGHT)]

    def rect(x: int, y: int, w: int, h: int, color: tuple[int, int, int]) -> None:
        for yy in range(max(0, y), min(HEIGHT, y + h)):
            x0, x1 = max(0, x), min(WIDTH, x + w)
            rows[yy][x0 * 3:x1 * 3] = bytes(color) * (x1 - x0)

    def text(line: str, left: int, top: int, scale: int, color: tuple[int, int, int]) -> None:
        for ch in line:
            for gy, row in enumerate(GLYPHS[ch].split("|")):
                for gx, on in enumerate(row):
                    if on == "#":
                        rect(left + gx * scale, top + gy * scale, scale, scale, color)
            left += 6 * scale

    for y in range(0, HEIGHT, 36):
        rect(0, y, WIDTH, 3, (205, 170, 120))  # 나무 탁자의 결
    rect(40, 40, 250, 120, (255, 248, 230))  # 가게 간판
    text("NEW BREAD", 60, 80, 4, (80, 50, 30))
    shift = int(t * 12)  # 화면이 천천히 옆으로 움직인다
    rect(360 - shift, 210, 120, 90, (190, 120, 80))  # 빵 바구니
    if QR_FROM <= t < QR_TO:
        left, top = 380, 30  # 입장권과 그 QR 코드(조용한 여백 4칸 포함, 한 변 132픽셀)
        rect(left - 10, top - 10, 200, 230, (255, 255, 255))
        rect(left - 10, top - 10, 200, 34, (200, 70, 60))
        text("TICKET", left + 20, top - 4, 3, (255, 255, 255))
        qtop = top + 40
        rect(left + 24, qtop, (QR_SIZE + 8) * MODULE, (QR_SIZE + 8) * MODULE, (255, 255, 255))
        for y, row in enumerate(int(r, 16) for r in QR_TICKET.split()):
            for x in range(QR_SIZE):
                if row >> (QR_SIZE - 1 - x) & 1:
                    rect(left + 24 + (x + 4) * MODULE, qtop + (y + 4) * MODULE, MODULE, MODULE, (30, 25, 20))
    return b"".join(bytes(r) for r in rows)


def sheet_filter(font: str, interval: float) -> str:
    """SKILL.md의 모음 사진 명령과 같은 필터(글꼴 경로의 ':'는 ffmpeg 필터 문법대로 '\\:'로 쓴다)."""
    font = font.replace("\\", "/").replace(":", "\\:")
    return (f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{interval - 0.001:.3f})',"
            "pad=iw:ih+trunc(ih/8)*2:0:trunc(ih/8)*2,"
            f"drawtext=fontfile='{font}':text='%{{pts\\:hms}}':fontsize='min(w/8,h/10)':fontcolor=white:x=(w-tw)/2:y=h/40,"
            f"metadata=mode=add:key=qr_interval:value={interval:g},metadata=mode=print:key=qr_interval:file=times.txt,"
            "scale=480:480:force_original_aspect_ratio=decrease:force_divisible_by=2,tile=4x4")


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    examples, bindir, font = Path(argv[0]).resolve(), Path(argv[1]), argv[2]
    ffmpeg, ffprobe = (str(next(bindir.glob(n + "*"))) for n in ("ffmpeg", "ffprobe"))
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "video-qr.mp4"
        p = subprocess.Popen([ffmpeg, "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}",
                              "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-threads", "4",
                              "-flags:v", "+bitexact", str(video)], stdin=subprocess.PIPE)
        for i in range(FPS * SECONDS):
            p.stdin.write(frame(i / FPS))
        p.stdin.close()
        if p.wait() != 0:
            return 1
        sheets = Path(tmp) / "video-qr-sheets"
        sheets.mkdir()
        subprocess.run([ffmpeg, "-v", "error", "-threads", "4", "-i", str(video), "-vf", sheet_filter(font, 0.2),
                        "-fps_mode", "passthrough", "-flags:v", "+bitexact", "-q:v", "3", "qrsheet_%03d.jpg"],
                       cwd=sheets, check=True)
        subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "-o",
                        "duration.txt", str(video)], cwd=sheets, check=True)
        target = examples / "video-qr-sheets"
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(sheets, target)
        skill = examples.parent
        subprocess.run([sys.executable, "scripts/extract_content.py", "examples/video-qr.text.md", "--video", str(video),
                        "--video-sheets", "examples/video-qr-sheets", "--publish-at", "2026-12-10T18:00:00+09:00",
                        "--platform", "youtube", "--audience", "동네 구독자", "-o", "examples/video-qr.extract.json"],
                       cwd=skill, check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
