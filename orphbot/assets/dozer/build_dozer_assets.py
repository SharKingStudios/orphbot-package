from pathlib import Path
from PIL import Image
import numpy as np, cairosvg, io
root=Path(__file__).resolve().parent
svg=(root/'dozer_oled.svg').read_text()
face_start=svg.index('  <!-- eyes and smile -->')
prefix=svg[:face_start]
end='</g></svg>'
smile='  <path d="M 338,311 Q 360,327 378,302 L 393,282 Q 398,277 408,278 Q 433,282 446,258" fill="none" stroke="black" stroke-width="12"/>\n'
closed='  <g fill="none" stroke="black" stroke-width="11"><path d="M 321,266 Q 337,279 351,255"/><path d="M 395,230 Q 411,242 425,219"/></g>\n'
variants={'blink':prefix+closed+smile+end}
mask_svg=svg.replace('<rect width="500" height="500" fill="black"/>','').replace('"black"','"white"')
def render(s,w):
 im=Image.open(io.BytesIO(cairosvg.svg2png(bytestring=s.encode(),output_width=w,output_height=w))).convert('RGBA')
 bg=Image.new('RGBA',im.size,(0,0,0,255)); bg.alpha_composite(im)
 return np.array(bg.convert('L'))>=128

def array(name,a):
 data=np.packbits(a,axis=1).ravel(); lines=['    '+', '.join(f'0x{x:02X}' for x in data[i:i+16])+',' for i in range(0,len(data),16)]
 return f'const uint8_t {name}[] PROGMEM = {{\n'+ '\n'.join(lines)+'\n};\n'

out=['#pragma once\n#if defined(ARDUINO)\n#include <Arduino.h>\n#else\n#include <stdint.h>\n#include <stddef.h>\n#ifndef PROGMEM\n#define PROGMEM\n#endif\n#ifndef pgm_read_byte\n#define pgm_read_byte(p) (*(const uint8_t*)(p))\n#endif\n#endif\n\n// Row-major, MSB-first, 1 bit per pixel, compatible with Adafruit GFX.\n// Artwork: 1 = lit pixel. Mask: 1 = opaque sprite (including dark interior).\n// All expressions share one silhouette and the original canvas alignment.\n']
for w in (128,):
 a={'normal':np.array(Image.open(root/f'dozer_{w}x{w}.png').convert('1'),dtype=bool)}
 # Preserve the original bitmap exactly outside the changed eye pixels.
 baseline=render(svg,w)
 for k,s in variants.items():
  changed=render(s,w)
  a[k]=np.where(baseline!=changed,changed,a['normal'])
 m=render(mask_svg,w)
 for v in a.values(): m|=v
 out.append(f'constexpr uint16_t DOZER_{w}_WIDTH = {w};\nconstexpr uint16_t DOZER_{w}_HEIGHT = {w};\n')
 for k,v in {**a,'mask':m}.items():
  name=f'dozer_{w}x{w}'+('' if k=='normal' else '_'+k)
  out.append(array(name,v))
  if k=='mask': Image.fromarray(v).save(root/f'{name}.png')
(root/'dozer_oled.h').write_text('\n'.join(out))
