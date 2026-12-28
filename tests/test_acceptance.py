"""What the palettes of every generated image must meet, measured on the hex colours."""

from itertools import product

import pytest
from golden_helpers import ASSIGNMENTS, MIN_CONTRAST

from colorice.contrast import contrast_ratio
from colorice.moods import MoodRegistry
from colorice.oklab import hex_to_oklab, oklab_chroma
from colorice.pipeline import build_palette


@pytest.mark.parametrize(
    ("mood", "assignment"), list(product(MoodRegistry.list_names(), ASSIGNMENTS))
)
def test_dark_palettes(extractions, mood, assignment):
    previous = 0.0
    for image, extraction in sorted(
        extractions.items(), key=lambda item: item[1].mean_lightness
    ):
        palette = build_palette(
            extraction,
            MoodRegistry.get(mood),
            min_contrast=MIN_CONTRAST,
            light=False,
            semantic=ASSIGNMENTS[assignment],
        )
        background = hex_to_oklab(palette[0])
        lightness = background[0]
        assert 0.145 <= lightness <= 0.285, image
        assert oklab_chroma(background) <= 0.035, image
        assert contrast_ratio(palette[7], palette[0]) >= 6.9, image
        assert contrast_ratio(palette[8], palette[0]) >= 4.4, image
        # A brighter image never gets a clearly darker background.
        assert lightness >= previous - 0.005, image
        previous = lightness
