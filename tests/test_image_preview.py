from io import BytesIO
import pytest
from PIL import Image
from app.views.image_preview import decode_image

@pytest.mark.parametrize("fmt",["PNG","JPEG"])
def test_decode_in_memory(fmt):
    with BytesIO() as stream:
        Image.new("RGB",(40,30),"green").save(stream,format=fmt)
        image=decode_image(stream.getvalue())
    assert image.size==(40,30)
    assert image.mode=="RGBA"

def test_invalid_image():
    with pytest.raises(ValueError):
        decode_image(b"not an image")
