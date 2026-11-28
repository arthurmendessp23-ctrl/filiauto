"""Generate labeled visual fixtures using the actual Vitrine Moderna compositor."""
import sys
import os
from pathlib import Path
SAMPLE_ROOT = Path(os.getenv('FILIAUTO_SAMPLE_ROOT', str(Path(__file__).resolve().parents[1])))
sys.path.insert(0, str(SAMPLE_ROOT))
from server.art import product_image, render
from server.art import font
from PIL import Image, ImageDraw


def main():
    root = SAMPLE_ROOT
    fixtures = root / "tests/fixtures"
    target = Path(os.getenv('FILIAUTO_SAMPLE_OUTPUT', str(root / 'test-output/art')))
    target.mkdir(parents=True, exist_ok=True)
    logo = Image.new('RGBA', (540,150))
    draw = ImageDraw.Draw(logo)
    draw.rounded_rectangle((5,5,135,135), radius=35, fill='#164b3b')
    draw.text((40,12),'f',font=font(100,True),fill='#d8ef9a')
    draw.text((155,22),'VITRINE',font=font(56,True),fill='#164b3b')
    draw.text((160,92),'DEMONSTRAÇÃO',font=font(22),fill='#164b3b')
    logo.save(target/'demo-logo.png')
    products = [
        ("headphones", "Fone de ouvido", 12990, "#164b3b", True),
        ("sneaker", "Tênis para o dia a dia", 19990, "#562d29", False),
        ("beauty", "Sua rotina de autocuidado", 6990, "#494936", False),
        ("phone", "Seu novo celular", 99990, "#173e47", False),
        ("appliance", "Mais possibilidades na cozinha", 34990, "#263e35", False),
    ]
    for filename, title, price, color, remove in products:
        image = product_image((fixtures / (filename + ".jpg")).read_bytes())
        for format_name in ("square", "portrait", "story"):
            value = {"name": title, "headline": title, "price_cents": price, "brand": "VITRINE · DEMONSTRAÇÃO", "color": color, "secondary_color": "#d8ef9a", "demo": True, "_logo": logo}
            (target / (filename + "-" + format_name + ".png")).write_bytes(render(value, image, format_name, remove))
    print("Quinze artes demonstrativas geradas com o compositor Vitrine Moderna v3.")


if __name__ == "__main__":
    main()
