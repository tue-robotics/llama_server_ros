"""The model catalogue (cmake/models.cmake): every model pinned by revision and SHA256"""

import re
import unittest
from pathlib import Path

CATALOGUE = Path(__file__).resolve().parents[1] / "cmake" / "models.cmake"


def models():
    """
    The llama_server_ros_add_to_catalogue calls of the catalogue.

    Example: "llama_server_ros_add_to_catalogue(qwen3.5-0.8b\\n  REPOSITORY unsloth/... REVISION 6ab4...)" ->
    {"qwen3.5-0.8b": {"REPOSITORY": "unsloth/...", "REVISION": "6ab4...", ...}}
    """
    found = {}
    for name, body in re.findall(
        r"^llama_server_ros_add_to_catalogue\((\S+)\s(.*?)^\)", CATALOGUE.read_text(), re.M | re.S
    ):
        words = body.split()
        found[name] = dict(zip(words[::2], words[1::2]))
    return found


class TestCatalogue(unittest.TestCase):
    def test_the_development_model_and_the_hero2_candidates_are_there(self):
        self.assertEqual({"qwen3.5-0.8b", "qwen3.5-4b", "qwen3.5-9b", "qwen3-vl-4b", "gemma-4-e4b"}, set(models()))

    def test_every_model_is_pinned(self):
        for name, model in models().items():
            self.assertRegex(model["REVISION"], r"^[0-9a-f]{40}$", name)
            self.assertRegex(model["MODEL_SHA256"], r"^[0-9a-f]{64}$", name)
            self.assertRegex(model["MMPROJ_SHA256"], r"^[0-9a-f]{64}$", name)
            self.assertTrue(model["MODEL"].endswith(".gguf") and model["MMPROJ"].endswith(".gguf"), name)
            self.assertIn("Q4_K_M", model["MODEL"], name)
            self.assertIn("F16", model["MMPROJ"], name)


if __name__ == "__main__":
    unittest.main()
