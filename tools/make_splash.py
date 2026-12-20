"""Android splash screens: Devils red with the app icon artwork in the middle."""
import glob
from PIL import Image
art0 = Image.open("tools/icon-1024.png")
for p in glob.glob("android/app/src/main/res/drawable*/splash.png"):
    w, h = Image.open(p).size
    im = Image.new("RGB", (w, h), (206, 17, 38))
    s = int(min(w, h) * 0.42)
    im.paste(art0.resize((s, s), Image.LANCZOS), ((w - s) // 2, (h - s) // 2))
    im.save(p)
print("splash images written")
