"""Masque les octets du milieu des adresses IPv4 visibles dans une capture (a.b.c.d -> a.###.###.d).

Usage : python3 mask_ips.py source.png destination.png
Plusieurs passes d'OCR (niveaux de gris, canaux RGB, inversions, seuillage) pour
retrouver les adresses affichées en couleur dans les terminaux.
"""
import re
import sys
from PIL import Image, ImageFilter, ImageOps
import pytesseract

IP = re.compile(r'(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})')


def variants(big):
    g = ImageOps.grayscale(big)
    out = [g, ImageOps.invert(g)]
    for c in big.split():
        out += [c, ImageOps.invert(c)]
    out += [v.point(lambda p: 255 if p > 110 else 0) for v in (g, ImageOps.invert(g))]
    return out


def boxes(im, scale=3):
    big = im.resize((im.width * scale, im.height * scale), Image.LANCZOS)
    result = set()
    for img in variants(big):
        for psm in ('11', '6'):
            d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT,
                                          config='--psm ' + psm)
            for i, w in enumerate(d['text']):
                w = w or ''
                for m in IP.finditer(w):
                    x, y = d['left'][i] / scale, d['top'][i] / scale
                    ww, hh = d['width'][i] / scale, d['height'][i] / scale
                    n = len(w)
                    cw = ww / n
                    x0 = x + cw * m.start(2) - 1
                    x1 = x + cw * m.end(3) + max(2, 0.6 * cw)
                    result.add((int(x0), int(y - 2), int(x1), int(y + hh + 2)))
    return result


def mask(src, dst):
    im = Image.open(src).convert('RGB')
    bs = boxes(im)
    for (x0, y0, x1, y1) in bs:
        box = (max(0, x0), max(0, y0), min(im.width, x1), min(im.height, y1))
        if box[2] - box[0] < 3 or box[3] - box[1] < 3:
            continue
        reg = im.crop(box)
        small = reg.resize((max(1, reg.width // 6), max(1, reg.height // 6)))
        im.paste(small.resize(reg.size, Image.NEAREST).filter(ImageFilter.GaussianBlur(2)), box)
    im.save(dst)
    return len(bs)


if __name__ == '__main__':
    print(mask(sys.argv[1], sys.argv[2]))
