# Dozer OLED mascot V5 — marketing screensaver — 128×64

This version targets a monochrome 128×64 OLED (a common 0.96-inch module size; verify your specific controller and resolution). The display buffer is 1,024 bytes, MSB-first, row-major. The 128×128 source artwork is intentionally retained for transformation; it is not the screen size. The resting sprite is about 100×54 pixels, anchored near y=62, retaining approximately the previous width. Vertical scale and jumps are constrained to fit the shorter screen. The mouth is unchanged in all actions; only the eyes blink or close during sleep. Sleep is not selected by the screensaver. There are three source arrays: original artwork, blink artwork and silhouette mask (6,144 bytes total).

## Existing Adafruit GFX-compatible display

Copy `dozer_oled.h` and `dozer_animator.h` into your project. Initialize the actual display using the appropriate driver. Example (assuming `display` already exists and is initialized):

```cpp
#include "dozer_animator.h"
using Mascot = DozerAnimator<128, 64>;
Mascot dozer;

// In setup(), after initializing display:
// dozer.begin(millis());

// In loop():
// if (dozer.update(millis())) {
//     display.drawBitmap(0, 0, dozer.data(), 128, 64, 1, 0);
//     display.display();
// }
```

The default frame interval is 50 ms (20 FPS target); actual refresh depends on the processor and bus. `setFrameInterval(ms)` changes the interval. `setAutoplay(false)` disables random actions but keeps idle and blinking. `setEffects(false)` disables the shader visuals. The default autoplay is the curated screensaver. Actions can be triggered on robot events using `dozer.trigger(Mascot::Action::Happy, millis())`; available actions are Idle, Hop, Happy, Curious, Sleep, Wave, Ripple. The renderer itself has no blocking delays. The OLED driver may block during transfer.

The mask defines the whole opaque sprite, including dark areas, and is sampled using the same transform as the artwork. Inversion wave XORs the complete scene; warped halftone draws outside the mask, while a curved, dithered band progressively inverts the interior of the sprite. The outer contour stays in its original polarity. Both edges of the band travel off-screen, with no timed global sprite inversion. The breathing phase remains continuous between actions. The bitmap buffer is **not** native SSD1306 page order; Adafruit GFX handles this conversion.

## Screensaver playlist

Idle breathing and blinking run between randomly selected Hop, Happy and Curious actions. The first shader follows three character actions; thereafter three or four character actions precede every shader. Happy and Hop each have twice the selection weight of Curious before excluding the last character action. Wave and Ripple alternate, and character actions never repeat consecutively, even across shaders. The idle gap after each action is 0.9–2.2 seconds. Sleep is available only through an explicit trigger. Explicit triggers can override the automatic playlist; the constraints govern autoplay. Manual character and shader triggers also update the playlist history. Disable effects with `setEffects(false)` for character-only autoplay. The optional constructor seed selects a deterministic random sequence; use a hardware-derived seed if desired.

## Preview and verification

`dozer_128x64.gif` is an actual 128×64 pixel, 34.4-second preview rendered from the autonomous screensaver at 20 FPS. `dozer_128x64_enlarged.gif` is the same frames at 4× nearest-neighbor enlargement for viewing only. The GIF repeats the recorded preview; the embedded playlist keeps selecting actions indefinitely. Native C++11 build passed warnings-as-errors and undefined-behavior/bounds sanitizers, frame timing, rollover and border tests, and 100 simulated minutes of playlist tests across 20 seeds (1,559 actions, including 346 shaders). A separate 128×64 ripple-only preview and shader transition test are included. The test confirms that both the first and last ripple frames exactly match the ordinary idle renderer at the same time. No physical OLED has been tested.

To regenerate, install Python dependencies Pillow, NumPy and CairoSVG, then run:

```
python build_dozer_assets.py
g++ -std=c++11 -O2 -Wall -Wextra demo.cpp -o demo
./demo
python render_preview.py
g++ -std=c++11 -O2 -Wall -Wextra shader_test.cpp -o shader_test
./shader_test
```
