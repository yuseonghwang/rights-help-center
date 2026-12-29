#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""og-image.png (1200×630) 생성 — 외부 이미지 없이 Pillow로 그립니다."""
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
OUT = os.path.join(ROOT, "og-image.png")

SANS = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
SERIF = "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


def main():
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#f5f1e8")
    d = ImageDraw.Draw(img)

    # 오른쪽 진한 남색 패널
    d.rectangle([760, 0, W, H], fill="#123f5c")
    d.ellipse([820, -120, 1200, 260], fill="#1b5a7d")
    d.ellipse([900, 330, 1260, 690], fill="#0d314a")

    # 왼쪽 상단 브랜드 마크
    d.rounded_rectangle([64, 56, 132, 124], radius=16, fill="#123f5c")
    d.line([98, 72, 98, 108], fill="#ffffff", width=4)
    d.line([84, 80, 112, 80], fill="#ffffff", width=4)
    d.line([84, 80, 77, 92], fill="#ffffff", width=4)
    d.line([84, 80, 91, 92], fill="#ffffff", width=4)
    d.line([112, 80, 105, 92], fill="#ffffff", width=4)
    d.line([112, 80, 119, 92], fill="#ffffff", width=4)
    d.line([88, 108, 108, 108], fill="#ffffff", width=4)

    d.text((148, 70), "권리도움센터", font=font(SERIF, 40), fill="#18233a")
    d.text((150, 116), "무료 법률정보 · 권리정보 지원", font=font(SANS, 20), fill="#5a6680")

    # 슬로건
    d.text((64, 190), "법을 몰라서", font=font(SERIF, 66), fill="#18233a")
    d.text((64, 270), "권리를 포기하는", font=font(SERIF, 66), fill="#18233a")
    d.text((64, 350), "사람이 없도록.", font=font(SERIF, 66), fill="#18233a")

    d.rectangle([64, 446, 130, 452], fill="#f2b45a")
    d.text((64, 470), "쉬운 법률사전 · 문서 작성 도우미 · 무료 법률지원기관 · 권리정보 자료실",
           font=font(SANS, 21), fill="#35435d")

    # 4대 원칙 태그
    x = 64
    for label in ("무료", "접근성", "정확성", "공익성"):
        w = d.textlength(label, font=font(SANS, 20)) + 36
        d.rounded_rectangle([x, 530, x + w, 572], radius=21, fill="#ffffff", outline="#b3a890", width=2)
        d.text((x + 18, 539), label, font=font(SANS, 20), fill="#123f5c")
        x += w + 10

    # 오른쪽: 저울 + 문서
    d.rounded_rectangle([820, 130, 1090, 500], radius=20, fill="#1c5f80", outline="#7fb3cd", width=2)
    for i, w in enumerate((180, 150, 200, 120, 170, 90)):
        y = 170 + i * 40
        d.rounded_rectangle([850, y, 850 + w, y + 12], radius=6,
                            fill="#f2b45a" if i == 0 else "#d7e6ef")
    d.ellipse([940, 330, 1130, 520], fill="#0c2e44", outline="#f2b45a", width=4)
    cx, cy = 1035, 425
    d.line([cx, cy - 58, cx, cy + 58], fill="#ffffff", width=6)
    d.line([cx - 44, cy - 34, cx + 44, cy - 34], fill="#ffffff", width=6)
    d.line([cx - 64, cy + 14, cx + 64, cy + 14], fill="#ffffff", width=6)
    d.polygon([(cx - 44, cy - 34), (cx - 62, cy + 2), (cx - 26, cy + 2)], outline="#ffffff")
    d.line([cx - 44, cy - 34, cx - 62, cy + 2], fill="#ffffff", width=5)
    d.line([cx - 62, cy + 2, cx - 26, cy + 2], fill="#ffffff", width=5)
    d.line([cx - 44, cy - 34, cx - 26, cy + 2], fill="#ffffff", width=5)
    d.line([cx + 44, cy - 34, cx + 26, cy + 2], fill="#ffffff", width=5)
    d.line([cx + 26, cy + 2, cx + 62, cy + 2], fill="#ffffff", width=5)
    d.line([cx + 44, cy - 34, cx + 62, cy + 2], fill="#ffffff", width=5)
    d.line([cx - 24, cy + 56, cx + 24, cy + 56], fill="#ffffff", width=6)

    d.text((64, 584), "본 서비스는 일반적인 법률정보 제공과 사실관계 정리를 돕는 도구이며,",
           font=font(SANS, 15), fill="#5a6680")
    d.text((64, 606), "법률전문가의 확정적인 판단이나 법률상담·대리가 아닙니다.",
           font=font(SANS, 15), fill="#5a6680")

    img.save(OUT, "PNG", optimize=True)
    print("saved:", OUT, os.path.getsize(OUT))


if __name__ == "__main__":
    main()
