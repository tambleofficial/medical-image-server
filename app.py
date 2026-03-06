import os
import io

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw, ImageFont, ImageColor
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="WP Posting SaaS - Image Factory", version="0.2.0")

FONT_PATH = os.getenv("FONT_PATH", "fonts/NotoSerifKR-VF.ttf")
FONT_SIZE = int(os.getenv("FONT_SIZE", "80"))
TEXT_COLOR = os.getenv("TEXT_COLOR", "#FFFFFF")
STROKE_COLOR = os.getenv("STROKE_COLOR", "#000000")
STROKE_WIDTH = int(os.getenv("STROKE_WIDTH", "3"))
TIMEOUT = int(os.getenv("HTTP_TIMEOUT", "15"))


class GenerateRequest(BaseModel):
    keyword: str
    background_url: str
    overlay_opacity: float = Field(default=0.3, ge=0.0, le=1.0)


def _load_font(font_path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        if not font_path or not os.path.exists(font_path):
            raise FileNotFoundError(f"FONT_PATH not found: {font_path}")
        return ImageFont.truetype(font_path, size=size)
    except Exception as e:
        try:
            return ImageFont.truetype("DejaVuSans.ttf", size=size)
        except Exception:
            raise RuntimeError(f"Font load failed: {e}")


def _clamp_opacity(value: float) -> float:
    return max(0.1, min(0.9, float(value)))


def make_banner(background_bytes: bytes, keyword: str, overlay_opacity: float) -> bytes:
    try:
        img = Image.open(io.BytesIO(background_bytes)).convert("RGBA")

        overlay_opacity = _clamp_opacity(overlay_opacity)
        alpha = int(255 * overlay_opacity)
        overlay = Image.new("RGBA", img.size, (0, 0, 0, alpha))
        img = Image.alpha_composite(img, overlay)

        draw = ImageDraw.Draw(img)
        font = _load_font(FONT_PATH, FONT_SIZE)

        bbox = draw.textbbox((0, 0), keyword, font=font, stroke_width=STROKE_WIDTH)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]

        x = (img.width - text_w) // 2
        y = (img.height - text_h) // 2

        draw.text(
            (x, y),
            keyword,
            font=font,
            fill=ImageColor.getrgb(TEXT_COLOR),
            stroke_fill=ImageColor.getrgb(STROKE_COLOR),
            stroke_width=STROKE_WIDTH,
        )

        out = io.BytesIO()
        img.save(out, format="PNG", optimize=True)
        return out.getvalue()

    except Exception as e:
        raise RuntimeError(f"make_banner failed: {e}")


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/generate")
def generate(req: GenerateRequest):
    try:
        keyword = req.keyword.strip()
        if not keyword:
            raise HTTPException(status_code=400, detail="keyword is required")

        r = requests.get(req.background_url, timeout=TIMEOUT)
        if r.status_code != 200:
            raise HTTPException(
                status_code=400,
                detail=f"background download failed: {r.status_code}",
            )

        png_bytes = make_banner(
            background_bytes=r.content,
            keyword=keyword,
            overlay_opacity=req.overlay_opacity,
        )

        return Response(content=png_bytes, media_type="image/png")

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))