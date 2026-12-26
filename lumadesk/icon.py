"""The LumaDesk icon, drawn at any size: a dark screen in front of a coloured glow."""
from PIL import Image, ImageDraw, ImageFilter


def draw(size=64):
    k = size / 64
    at = lambda box: tuple(v * k for v in box)
    img = Image.new("RGBA", (size, size))
    d = ImageDraw.Draw(img)
    for box, c in (((2, 6, 34, 34), "#19E3B1"), ((30, 6, 62, 34), "#6B5BFF"), ((2, 28, 34, 56), "#FFB46B"), ((30, 28, 62, 56), "#FF4D6D")):
        d.ellipse(at(box), fill=c)
    img = img.filter(ImageFilter.GaussianBlur(4 * k))
    ImageDraw.Draw(img).rounded_rectangle(at((12, 16, 52, 46)), 5 * k, fill="#17181D", outline="#ECEAE4", width=round(3 * k))
    return img
