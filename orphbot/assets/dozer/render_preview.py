from pathlib import Path
import numpy as np
from PIL import Image
root=Path(__file__).resolve().parent
raw=np.fromfile(root/'frames.bin',dtype=np.uint8).reshape(-1,64,16)
frames=[Image.fromarray(np.unpackbits(f,axis=1)*255).convert('1') for f in raw]
frames[0].save(root/'dozer_128x64.png')
frames[0].save(root/'dozer_128x64.gif',save_all=True,append_images=frames[1:],duration=50,loop=0,optimize=True,disposal=2)
large=[f.resize((512,256),Image.Resampling.NEAREST) for f in frames]
large[0].save(root/'dozer_128x64_enlarged.gif',save_all=True,append_images=large[1:],duration=50,loop=0,optimize=True,disposal=2)
large[0].save(root/'dozer_128x64_enlarged.png')
assert frames[0].size==(128,64)
print('Frames:',len(frames),'Dimensions:',frames[0].size,'Idle lit bounds:',frames[0].getbbox())
