"""Read only actual images from the local clipboard, never URLs or text."""
from io import BytesIO
import sys
from PIL import Image, ImageGrab
from app.services.anexo_rules import MAX_FILE

MAX_PIXELS = 25_000_000

def image_to_png(image):
    if not isinstance(image,Image.Image):
        raise ValueError("Nenhuma imagem copiada. Use Copiar imagem, não Copiar link.")
    if image.width*image.height>MAX_PIXELS:
        raise ValueError("Imagem muito grande. Copie uma imagem menor (até 25 megapixels).")
    # Fresh image strips metadata; retain transparency when present.
    converted=image.convert("RGBA" if "A" in image.getbands() else "RGB")
    clean=Image.new(converted.mode,converted.size)
    clean.paste(converted)
    with BytesIO() as stream:
        clean.save(stream,format="PNG")
        data=stream.getvalue()
    if len(data)>MAX_FILE:
        raise ValueError("Imagem colada excede 10 MiB. Copie uma imagem menor.")
    return data

def clipboard_png():
    try:
        image=ImageGrab.grabclipboard()
    except (OSError,NotImplementedError,RuntimeError) as exc:
        message=("Não foi possível ler a área de transferência. No Linux, instale xclip (X11) "
                 "ou wl-clipboard (Wayland) e copie a imagem novamente." if sys.platform.startswith("linux")
                 else "Não foi possível ler a área de transferência. Copie a imagem novamente.")
        raise ValueError(message) from exc
    return image_to_png(image)
