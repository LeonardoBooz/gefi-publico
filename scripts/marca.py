"""Gera os arquivos da marca a partir da arte em `resource/`.

A arte original é grande demais para servir direto (o ícone tem 1254px).
Este script produz o que o site, o navegador e o app instalado pedem:

- `marca/gefi-<lado>.png`: o ícone do app (rosto sobre o quadrado marinho),
  com os cantos transparentes. É o logotipo e o favicon.
- `marca/gefi-maskable-<lado>.png` e `gefi-180.png`: o rosto sobre marinho
  sangrando até a borda, porque Android e iOS recortam o formato sozinhos.
  O rosto fica no miolo de 62%, longe da zona que pode ser cortada.
- `favicon.ico` multirresolução.
- `mascote/<pose>-<lado>.webp`: as poses do Gefi, aparadas e quadradas.

Refaça sempre que a arte mudar:  python scripts/marca.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parent.parent
ORIGEM = RAIZ / "resource"
PUBLICO = RAIZ / "frontend" / "public"
MARCA = PUBLICO / "marca"
MASCOTE = PUBLICO / "mascote"

# Marinho do fundo do ícone, amostrado da arte.
MARINHO = (1, 26, 63)
POSES = ("saudacao", "apresentando", "ideia", "afirmativo", "reflexivo", "rosto")


def _aparar(imagem: Image.Image) -> Image.Image:
    return imagem.crop(imagem.getchannel("A").getbbox())


def _quadrar(imagem: Image.Image, folga: float = 0.0) -> Image.Image:
    lado = round(max(imagem.size) * (1 + folga))
    tela = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    tela.paste(imagem, ((lado - imagem.width) // 2, (lado - imagem.height) // 2), imagem)
    return tela


def icone_recortado() -> Image.Image:
    """O quadrado marinho do ícone, sem o fundo preto em volta."""
    bruto = Image.open(ORIGEM / "icone.png").convert("RGB")
    # Tudo que não é quase-preto é o cartão: dá a caixa dele.
    cinza = bruto.convert("L").point(lambda v: 255 if v > 12 else 0)
    caixa = cinza.getbbox()
    # Um pouco para dentro: a borda da arte tem sombra escura que viraria halo.
    margem = round((caixa[2] - caixa[0]) * 0.012)
    cartao = bruto.crop((caixa[0] + margem, caixa[1] + margem, caixa[2] - margem, caixa[3] - margem))
    lado = min(cartao.size)
    cartao = cartao.crop((0, 0, lado, lado)).convert("RGBA")
    # Cantos transparentes com o mesmo raio da arte (~17% do lado).
    mascara = Image.new("L", (lado * 4, lado * 4), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, lado * 4 - 1, lado * 4 - 1), radius=round(lado * 4 * 0.2), fill=255)
    cartao.putalpha(mascara.resize((lado, lado), Image.LANCZOS))
    return cartao


def rosto_sobre_marinho(lado: int, miolo: float = 0.62) -> Image.Image:
    rosto = _quadrar(_aparar(Image.open(ORIGEM / "gefi_rosto.png").convert("RGBA")))
    fundo = Image.new("RGBA", (lado, lado), MARINHO + (255,))
    # Leve brilho no centro, como na arte do ícone.
    brilho = Image.new("L", (lado, lado), 0)
    ImageDraw.Draw(brilho).ellipse((lado * 0.1, lado * 0.05, lado * 0.9, lado * 0.85), fill=70)
    from PIL import ImageFilter

    brilho = brilho.filter(ImageFilter.GaussianBlur(lado * 0.12))
    fundo = Image.composite(Image.new("RGBA", (lado, lado), (24, 60, 120, 255)), fundo, brilho)
    tamanho = round(lado * miolo)
    rosto = rosto.resize((tamanho, tamanho), Image.LANCZOS)
    fundo.paste(rosto, ((lado - tamanho) // 2, (lado - tamanho) // 2), rosto)
    return fundo.convert("RGB")


def main() -> None:
    MARCA.mkdir(parents=True, exist_ok=True)
    MASCOTE.mkdir(parents=True, exist_ok=True)

    cartao = icone_recortado()
    for lado in (512, 192, 96, 64, 48, 32):
        reduzido = cartao.resize((lado, lado), Image.LANCZOS)
        if lado >= 192:
            # Entra no cache do app instalado: 256 cores bastam e cortam o peso.
            reduzido = reduzido.quantize(256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.FLOYDSTEINBERG)
        reduzido.save(MARCA / f"gefi-{lado}.png", optimize=True)
    for lado in (512, 192):
        rosto_sobre_marinho(lado).save(MARCA / f"gefi-maskable-{lado}.png", optimize=True)
    rosto_sobre_marinho(180, miolo=0.78).save(MARCA / "gefi-180.png", optimize=True)
    cartao.resize((64, 64), Image.LANCZOS).save(PUBLICO / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])

    for pose in POSES:
        arte = _quadrar(_aparar(Image.open(ORIGEM / f"gefi_{pose}.png").convert("RGBA")), folga=0.04)
        for lado in (160, 320, 640):
            if pose == "reflexivo" and lado > 320:
                continue  # a arte dessa pose é pequena; não inventamos pixel.
            arte.resize((lado, lado), Image.LANCZOS).save(MASCOTE / f"{pose}-{lado}.webp", "WEBP", quality=86, method=6)

    for arquivo in sorted([*MARCA.glob("*.png"), *MASCOTE.glob("*.webp"), PUBLICO / "favicon.ico"]):
        print(f"{arquivo.relative_to(PUBLICO)}  {arquivo.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
