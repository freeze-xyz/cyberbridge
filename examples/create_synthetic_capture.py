"""Generate a small, explicitly synthetic image for the local Secure walkthrough."""

from argparse import ArgumentParser
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("RGB", (1040, 600), "#eaf2ef")
    draw = ImageDraw.Draw(canvas)

    def label(point, value, size=22, color="#1e3435"):
        draw.text(point, value, fill=color, font=ImageFont.load_default(size=size))

    draw.rectangle((0, 0, 1040, 132), fill="#10353a")
    label((70, 34), "CYBERBRIDGE SYNTHETIC EVIDENCE", 20, "#ccf49d")
    label((70, 63), "Demonstration account security", 34, "#ffffff")
    draw.rounded_rectangle((70, 166, 970, 515), radius=20, fill="#ffffff", outline="#bacec9", width=2)
    label((106, 209), "Multi-factor authentication", 30)
    label((106, 276), "Second sign-in step", 23)
    draw.rounded_rectangle((735, 265, 920, 315), radius=18, fill="#edf6db")
    label((760, 277), "Enabled", 23, "#28460f")
    draw.line((106, 346, 920, 346), fill="#d6e1e0", width=2)
    label((106, 377), "Scope shown: synthetic policy preview", 22)
    label((106, 438), "Enrollment and enforcement are not shown.", 21, "#416464")
    label((70, 548), "Fictitious example. No real account, recovery codes or customer data.", 18, "#416464")
    canvas.save(args.output, format="PNG", optimize=True)


if __name__ == "__main__":
    main()
