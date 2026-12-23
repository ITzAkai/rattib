# Hand-drawn draft of the app icon: a folder holding three index cards in order.
from PIL import Image, ImageDraw

S = 4  # supersample
img = Image.new("RGBA", (1024 * S, 1024 * S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
def box(x0, y0, x1, y1, r, fill):
    d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], r * S, fill=fill)

box(32, 32, 992, 992, 220, "#1D2026")
# folder back with tab
box(176, 232, 470, 420, 44, "#B9781F")
box(176, 288, 848, 800, 56, "#B9781F")
# three cards stepping up, right to left (Arabic reading order), lengths in order
for i, (x, top) in enumerate([(566, 190), (394, 262), (222, 334)]):
    box(x, top, x + 236, 700, 30, ["#F6F1E7", "#E6DFD0", "#D6CDBB"][i])
    for k in range(i + 1):  # 1, 2, 3 marks
        box(x + 40 + k * 56, top + 40, x + 76 + k * 56, top + 76, 18, "#1D2026")
# folder front
box(144, 500, 880, 840, 64, "#E6A23C")
box(312, 640, 712, 692, 26, "#1B1305")
img = img.resize((1024, 1024), Image.LANCZOS)
img.save("icon_draft.png")
