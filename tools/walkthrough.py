"""Render the captioned evidence replay with Pillow and imageio-ffmpeg on Windows."""
import csv
from functools import lru_cache
from pathlib import Path
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "artifacts/video-tools"))
import imageio_ffmpeg

study = root / "evidence/study-01"
rows = {r["id"]: r for r in csv.DictReader((study / "results.csv").open())}
navy, card, quiet, ink = "#091B29", "#112F42", "#A9C6D3", "#F5FAFC"
mint, gold, red = "#55DEC2", "#FFCA71", "#FF9583"
chapters = [
    ("main-01", "A signed update goes live", "P1   /   HEALTHY", mint,
     "B passes its 20-pulse check before confirmation.",
     "The observer compares the first service window with 100 generated pulses.",
     ["boot build=healthy", "diagnostic", "confirmed", "window"]),
    ("controls-08", "An unfamiliar signing key", "CONTROL   /   WRONG SIGNER", gold,
     "The image is intact. The signing key is untrusted.",
     "Selection fails before B runs. A keeps serving readings in the original slot.",
     ["boot build=A", "attempt", "selection", "window"]),
    ("main-17", "The update that loses readings", "P0   /   IMMEDIATE", red,
     "B confirms first. Only then does it count 18 of 20.",
     "The signed release stays active and drops every tenth pulse during service.",
     ["boot build=silent", "confirmed", "diagnostic", "window"]),
    ("main-18", "A second chance to say no", "P1   /   HEALTH GATE", mint,
     "Same signed B. Same fast trace. The gate catches the loss.",
     "B requests rollback while A is still eligible. The next boot returns to A.",
     ["diagnostic", "revert", "boot build=A", "window"]),
    ("controls-04", "A reset can reject a good build", "CONTROL   /   INTERRUPTION", gold,
     "A reset interrupts a healthy B before it confirms.",
     "A serves all 100 readings. Check the reset point before blaming the candidate.",
     ["boot build=healthy", "reset", "boot build=A", "window"]),
    ("main-16", "What the short check missed", "P1   /   DELAYED DEFECT", red,
     "B counts 20 of 20. The fault starts after pulse 50.",
     "Both policies missed this defect. Keep checking live totals after confirmation.",
     ["boot build=delayed", "diagnostic", "confirmed", "window"])
]

@lru_cache(None)
def font(name, size):
    return ImageFont.truetype("C:/Windows/Fonts/" + name + ".ttf", size)


def render(i, step):
    run, title, policy, color, line1, line2, fields = chapters[i]
    r = rows[run]
    image = Image.new("RGB", (1280, 720), navy)
    d = ImageDraw.Draw(image)
    def label(x, y, msg, size=23, fill=ink, face="segoeui", width=1160):
        f = font(face, size)
        assert f.getlength(msg) <= width, msg
        d.text((x, y), msg, fill, f, anchor="lt")
    label(60, 42, "PULSE COUNTER     /     ESP32-C3     /     QEMU EVIDENCE REPLAY", 19, mint, "consolab")
    label(1125, 42, f"0{i+1}   /   06", 19, quiet, "consolab")
    label(58, 90, title, 53, ink, "segoeuib")
    d.rounded_rectangle((60, 185, 1220, 492), 18, card)
    label(90, 213, policy, 20, color, "consolab")
    label(90, 266, r["observed"], 92, color, "segoeuib")
    label(275, 323, "/ 100", 30, quiet)
    label(92, 393, "SERVICE PULSES", 17, quiet, "consolab")
    label(92, 441, f"{r['final_build']}   /   {r['slot']}", 22, ink, "consola")
    d.line((415, 215, 415, 460), "#305567", 2)
    label(455, 213, "UART EXCERPTS    /    " + run + ".log", 19, quiet, "consolab")
    events = (study / "logs" / (run + ".log")).read_text().splitlines()
    for j, field in enumerate(fields):
        raw = [v[4:] for v in events if v.startswith("LAB " + field)][-1]
        if field.startswith("boot"):
            raw = raw.split(" rc=")[0]
        if field == "window":
            raw = raw.split(" state=")[0] + " count=" + r["observed"]
        label(455, 270 + j*51, raw, 19, color if j == step else ink, "consola", 747)
    label(60, 530, line1, 32, ink, "segoeuib")
    label(60, 587, line2, 26, quiet)
    label(60, 662, "SYNTHETIC READINGS     /     SOURCE d2c8346     /     CAPTIONED REPLAY", 17, quiet, "consola")
    for j in range(6):
        x = 935 + 48*j
        d.rounded_rectangle((x, 668, x+38, 673), 3, mint if j <= i else "#305567")
    return image


if __name__ == "__main__":
    fps = 4
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-s", "1280x720", "-r", str(fps), "-i", "-", "-c:v",
           "libx264", "-threads", "2", "-crf", "17", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(root / "demo/walkthrough.mp4")]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as encoder:
        for i in range(len(chapters)):
            for step in range(4):
                frame = render(i, step)
                if step == 3 and i == 3:
                    frame.save(root / "artifacts/preview.png")
                data = frame.tobytes()
                for _ in range(15):
                    encoder.stdin.write(data)
        encoder.stdin.close()
        if encoder.wait():
            raise SystemExit("Video encoding failed")
