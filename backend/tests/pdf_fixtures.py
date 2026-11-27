import argparse
import base64
import json
from contextlib import closing
from io import BytesIO

from PIL import Image
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.pdfgen.canvas import Canvas

from app.infrastructure.documents.pdf import open_pdf


def synthetic_pdf(
    pages: list[list[tuple[float, float, str]]],
    *,
    size: tuple[float, float] = (595, 842),
    rotation: int = 0,
    font_size: int = 16,
    password: str | None = None,
) -> bytes:
    output = BytesIO()
    display_size = size[::-1] if rotation in (90, 270) else size
    canvas = Canvas(
        output,
        pagesize=display_size,
        encrypt=StandardEncryption(password, ownerPassword="fixture-owner", strength=128)
        if password is not None
        else None,
    )
    for blocks in pages:
        canvas.setPageRotation(rotation)
        for x, y, text in blocks:
            paragraph = canvas.beginText(x, y)
            paragraph.setFont("Helvetica", font_size, font_size * 1.2)
            paragraph.textLines(text)
            canvas.drawText(paragraph)
        canvas.showPage()
    canvas.save()
    return output.getvalue()


def _first_page_png(content: bytes) -> bytes:
    output = BytesIO()
    with open_pdf(content) as document, closing(document[0]) as page:
        with closing(page.render(scale=2, rev_byteorder=True)) as bitmap, bitmap.to_pil() as raster:
            raster.save(output, format="PNG")
    return output.getvalue()


def _ocr_browser_fixtures() -> dict[str, bytes]:
    pages = [
        [
            (
                45,
                782,
                f"PRUEBA SINTETICA - NO ES UNA RECETA\nMedicamento: Prueba {number}\nDosis: DATO FICTICIO\n"
                "Frecuencia: una vez al día\nDuración: período ficticio\nInstrucciones: por la mañana",
            )
        ]
        for number in range(1, 5)
    ]
    pdf = synthetic_pdf(pages, font_size=18)
    png = _first_page_png(pdf)
    rotated = BytesIO()
    with Image.open(BytesIO(png)) as image, image.rotate(90, expand=True) as sideways:
        sideways.save(rotated, format="PNG")
    blank = BytesIO()
    with Image.new("RGB", (500, 500), "white") as image:
        image.save(blank, format="PNG")
    return {"pdf": pdf, "png": png, "rotated": rotated.getvalue(), "blank": blank.getvalue()}


def _cima_browser_fixtures() -> dict[str, bytes]:
    pdf = synthetic_pdf(
        [
            [
                (
                    40,
                    782,
                    "PRUEBA SINTETICA - NO ES UNA RECETA\nMedicamento: IBUPROFENO\n"
                    "Dosis: DATO FICTICIO CONFIRMADO\nFrecuencia: una vez al dia\n"
                    "Duracion: periodo ficticio\nInstrucciones: revision de prueba",
                )
            ]
        ],
        font_size=20,
    )
    return {"png": _first_page_png(pdf)}


def main() -> None:
    fixtures = {"ocr": _ocr_browser_fixtures, "cima": _cima_browser_fixtures}
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=fixtures)
    selected = fixtures[parser.parse_args().scenario]()
    print(json.dumps({name: base64.b64encode(content).decode("ascii") for name, content in selected.items()}))


if __name__ == "__main__":
    main()
