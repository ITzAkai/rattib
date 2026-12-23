# Cut the enhanced tile (icon_enhanced.jpg) out of its dark surround and pack icon.ico.
from PIL import Image, ImageDraw

tile = Image.open("icon_enhanced.jpg").convert("RGBA").resize((1024, 1024), Image.LANCZOS)
mask = Image.new("L", (4096, 4096), 0)
ImageDraw.Draw(mask).rounded_rectangle([8, 8, 4087, 4087], 940, fill=255)
tile.putalpha(mask.resize(tile.size, Image.LANCZOS))
tile.save("icon.png")
tile.save("icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])

sheet = Image.new("RGB", (420, 280), "#ffffff")
x = 10
for s in (256, 48, 32, 16):
    small = tile.resize((s, s), Image.LANCZOS)
    sheet.paste(small, (x, 12), small)
    x += s + 14
sheet.save("../_icon_check.png")
