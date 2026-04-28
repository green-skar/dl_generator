import unittest
from pathlib import Path

from PIL import Image

from dl_generator.composition import replace_smart_object


class CompositionTests(unittest.TestCase):
    def test_replace_smart_object_aspect_fill(self) -> None:
        base = Image.new("RGBA", (300, 200), (255, 255, 255, 255))
        src = Image.new("RGBA", (100, 300), (255, 0, 0, 255))
        out = replace_smart_object(base, src, (50, 20, 120, 80), opacity=1.0)
        self.assertEqual(out.size, (300, 200))
        self.assertEqual(out.mode, "RGBA")


if __name__ == "__main__":
    unittest.main()
