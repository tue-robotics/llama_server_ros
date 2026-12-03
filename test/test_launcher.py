"""The launcher: settings, finding a downloaded model, the command line"""

import shutil
import tempfile
import unittest
from pathlib import Path

from llama_server_ros.launcher import (
    LauncherError,
    build_command,
    find_model,
    load_settings,
    resources_folders,
)


class TempFolder(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.folder))

    def settings_file(self, text):
        path = self.folder / "llm_model_server.yaml"
        path.write_text(text)
        return path

    def download(self, resources, name):
        (resources / name).mkdir(parents=True)
        for file in ("model.gguf", "mmproj.gguf"):
            (resources / name / file).write_bytes(b"GGUF")


class TestSettings(TempFolder):
    def test_the_file_with_defaults_for_what_it_leaves_out(self):
        settings = load_settings(self.settings_file("model: qwen3.5-4b\nport: 8081\n"), environ={})
        self.assertEqual(
            ("qwen3.5-4b", 8081, "local", 2),
            (settings["model"], settings["port"], settings["alias"], settings["parallel"]),
        )

    def test_the_environment_chooses_another_model(self):
        settings = load_settings(self.settings_file("model: qwen3.5-4b\n"), {"LLAMA_SERVER_ROS_MODEL": "qwen3.5-0.8b"})
        self.assertEqual("qwen3.5-0.8b", settings["model"])

    def test_a_bare_off_in_yaml_is_still_off(self):
        settings = load_settings(self.settings_file("model: m\nreasoning: off\n"), environ={})
        self.assertEqual("off", settings["reasoning"])

    def test_mistakes_are_named(self):
        for text, message in (
            ("model: m\nmodle: x\n", "unknown settings modle"),
            ("port: 8080\n", "names no model"),
            ("model: [\n", "no valid YAML"),
        ):
            with self.assertRaisesRegex(LauncherError, message):
                load_settings(self.settings_file(text), environ={})
        with self.assertRaisesRegex(LauncherError, "do not exist"):
            load_settings(self.folder / "missing.yaml", environ={})


class TestFindModel(TempFolder):
    def test_a_downloaded_model_is_found_in_the_first_folder_that_has_it(self):
        first, second = self.folder / "first", self.folder / "second"
        self.download(second, "qwen3.5-4b")
        model, mmproj = find_model("qwen3.5-4b", [first, second])
        self.assertEqual((second / "qwen3.5-4b" / "model.gguf", second / "qwen3.5-4b" / "mmproj.gguf"), (model, mmproj))

    def test_a_missing_model_says_how_to_download_it_and_what_is_here(self):
        resources = self.folder / "resources"
        self.download(resources, "qwen3.5-0.8b")
        (resources / "catalogue.txt").write_text("qwen3.5-0.8b r f\nqwen3.5-4b r f\n")
        with self.assertRaises(LauncherError) as context:
            find_model("qwen3.5-4b", [resources])
        message = str(context.exception)
        self.assertIn("export LLAMA_SERVER_ROS_MODELS='qwen3.5-4b'", message)
        self.assertIn("tue-make --force-cmake llama_server_ros", message)
        self.assertIn("Downloaded here: qwen3.5-0.8b", message)

    def test_a_name_outside_the_catalogue_lists_the_known_ones(self):
        resources = self.folder / "resources"
        resources.mkdir()
        (resources / "catalogue.txt").write_text("qwen3.5-0.8b r f\n")
        with self.assertRaisesRegex(LauncherError, "not in the catalogue either; known are qwen3.5-0.8b"):
            find_model("qwen9", [resources])

    def test_the_build_folder_of_the_workspace_is_searched(self):
        self.assertEqual([Path("/ws/build/llama_server_ros/resources")], resources_folders({"TUE_ENV_WS_DIR": "/ws"}))


class TestCommand(TempFolder):
    def test_every_setting_becomes_its_option(self):
        settings = load_settings(
            self.settings_file(
                "model: m\nhost: 0.0.0.0\ncontext: 16384\ncache_ram: 512\nextra_arguments: ['--image-max-tokens', 512]\n"
            ),
            environ={},
        )
        command = build_command("/bin/llama-server", settings, "/r/m/model.gguf", "/r/m/mmproj.gguf")

        def option(name):
            return command[command.index(name) + 1]

        self.assertEqual("/bin/llama-server", command[0])
        self.assertEqual(
            ("/r/m/model.gguf", "/r/m/mmproj.gguf", "local", "0.0.0.0", "9931", "16384", "2", "all", "off", "512"),
            tuple(
                option(name)
                for name in (
                    "--model",
                    "--mmproj",
                    "--alias",
                    "--host",
                    "--port",
                    "--ctx-size",
                    "--parallel",
                    "--n-gpu-layers",
                    "--reasoning",
                    "--cache-ram",
                )
            ),
        )
        self.assertIn("--no-ui", command)
        self.assertEqual(["--image-max-tokens", "512"], command[-2:])


if __name__ == "__main__":
    unittest.main()
