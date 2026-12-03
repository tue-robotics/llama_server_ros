"""
How llama-server is started with a robot's settings: which model files, which options.

The settings are a YAML file in the robot's bringup, ``<robot>_bringup/parameters/llm/llm_model_server.yaml``:

    model: qwen3.5-4b        # a model of the catalogue (cmake/models.cmake), downloaded on this machine
    alias: local             # the model's name in the API; llm_client.yaml's backend names it as its model
    host: 127.0.0.1          # 0.0.0.0 to serve other machines
    port: 9931
    context: 32768           # tokens of all parallel requests together
    parallel: 2              # requests served at the same time (the planner and the VLM tools)
    gpu_layers: all          # layers on the GPU: all, auto or a number
    reasoning: "off"         # thinking off (36j); quoted, YAML reads a bare off as false
    cache_ram: 1024          # MiB of RAM for prompts kept between requests (llama-server's own default 8192)
    extra_arguments: []      # more llama-server options, e.g. ["--image-max-tokens", "512"]

``$LLAMA_SERVER_ROS_MODEL`` overrides the model, e.g. the small model on a development machine.
"""

import os
from pathlib import Path

import yaml

#: Every setting with its default
DEFAULTS = {
    "model": None,
    "alias": "local",
    "host": "127.0.0.1",
    "port": 9931,
    "context": 32768,
    "parallel": 2,
    "gpu_layers": "all",
    "reasoning": "off",
    # llama-server keeps the prompts of earlier requests in RAM to reuse them, up to 8192 MiB by default: with a new
    # image in every VLM request that grows until the limit, which took 8 GB on a 14 GB machine and the kernel killed
    # the server (2026-12-03). The instructions each slot reuses stay in that slot's own cache, apart from this.
    "cache_ram": 1024,
    "extra_arguments": [],
}
MODEL_VARIABLE = "LLAMA_SERVER_ROS_MODEL"
MODELS_VARIABLE = "LLAMA_SERVER_ROS_MODELS"


class LauncherError(Exception):
    """The server cannot be started: the settings are wrong or the model is not on this machine"""


def load_settings(path, environ=None):
    """
    Read the settings file, with the defaults for what it leaves out and $LLAMA_SERVER_ROS_MODEL for the model.

    Example: a file with "model: qwen3.5-4b" and "port: 8081" -> {"model": "qwen3.5-4b", "port": 8081,
    "alias": "local", "context": 32768, ...}

    :param path: the YAML file
    :param environ: process environment, default os.environ
    :return: dict with every key of DEFAULTS
    :raises LauncherError: when the file is missing, is no YAML, has unknown keys or names no model
    """
    environ = os.environ if environ is None else environ
    path = Path(path)
    if not path.is_file():
        raise LauncherError("The model server settings {} do not exist".format(path))
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as e:
        raise LauncherError("{} is no valid YAML: {}".format(path, e))
    if not isinstance(data, dict):
        raise LauncherError("{} must be a mapping of settings".format(path))
    if any(not isinstance(key, str) for key in data):
        raise LauncherError("{}: every setting needs a name, got {}".format(path, sorted(map(str, data))))
    unknown = set(data) - set(DEFAULTS)
    if unknown:
        raise LauncherError(
            "{}: unknown settings {}; known are {}".format(path, ", ".join(sorted(unknown)), ", ".join(DEFAULTS))
        )

    settings = dict(DEFAULTS, **data)
    if not isinstance(settings["extra_arguments"], list):
        raise LauncherError(
            '{}: extra_arguments must be a list, e.g. ["--image-max-tokens", 512], got {!r}'.format(
                path, settings["extra_arguments"]
            )
        )
    if environ.get(MODEL_VARIABLE):
        settings["model"] = environ[MODEL_VARIABLE]
    if not settings["model"]:
        raise LauncherError("{} names no model; set model, or {}".format(path, MODEL_VARIABLE))
    # YAML 1.1 reads a bare on/off as true/false
    if isinstance(settings["reasoning"], bool):
        settings["reasoning"] = "on" if settings["reasoning"] else "off"
    return settings


def resources_folders(environ=None, share_folder=None):
    """
    Where the downloaded models can be, in the order they are searched.

    Example: with TUE_ENV_WS_DIR=/home/amigo/ros/noetic -> [/home/amigo/ros/noetic/build/llama_server_ros/resources]

    :param environ: process environment, default os.environ: $LLAMA_SERVER_ROS_RESOURCES, then the workspace's build
        folder ($TUE_ENV_WS_DIR), as the bringup finds the YOLO and SAM models
    :param share_folder: the package's share folder of an install space, searched last; None to skip
    :return: list of Path
    """
    environ = os.environ if environ is None else environ
    folders = []
    if environ.get("LLAMA_SERVER_ROS_RESOURCES"):
        folders.append(Path(environ["LLAMA_SERVER_ROS_RESOURCES"]))
    if environ.get("TUE_ENV_WS_DIR"):
        folders.append(Path(environ["TUE_ENV_WS_DIR"]) / "build" / "llama_server_ros" / "resources")
    if share_folder:
        folders.append(Path(share_folder) / "resources")
    return folders


def downloaded_models(folder):
    """
    :param folder: a resources folder
    :return: sorted names of the models whose model.gguf and mmproj.gguf are in it
    """
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(d.name for d in folder.iterdir() if (d / "model.gguf").is_file() and (d / "mmproj.gguf").is_file())


def catalogue(folder):
    """
    The models the package knows, as written by the build (resources/catalogue.txt).

    Example: "qwen3.5-4b unsloth/Qwen3.5-4B-GGUF Qwen3.5-4B-Q4_K_M.gguf" -> ["qwen3.5-4b"]

    :param folder: a resources folder
    :return: list of model names; empty when the build wrote none
    """
    path = Path(folder) / "catalogue.txt"
    if not path.is_file():
        return []
    return [line.split()[0] for line in path.read_text().splitlines() if line.strip()]


def find_model(name, folders):
    """
    The files of a downloaded model.

    :param name: a model of the catalogue, e.g. "qwen3.5-4b"
    :param folders: resources folders to search, see resources_folders
    :return: (Path of model.gguf, Path of mmproj.gguf)
    :raises LauncherError: when it is not downloaded; the message says which models are and how to get this one
    """
    for folder in folders:
        model, mmproj = folder / name / "model.gguf", folder / name / "mmproj.gguf"
        if model.is_file() and mmproj.is_file():
            return model, mmproj

    downloaded = sorted({m for folder in folders for m in downloaded_models(folder)})
    known = next((catalogue(folder) for folder in folders if catalogue(folder)), [])
    message = "Model '{}' is not downloaded on this machine (searched {}).".format(
        name, ", ".join(str(f) for f in folders) or "nothing: set TUE_ENV_WS_DIR"
    )
    if known and name not in known:
        message += " It is not in the catalogue either; known are {}.".format(", ".join(known))
    else:
        message += (
            " To download it: export {}='{}' (add the others you want) and run "
            "tue-make --force-cmake llama_server_ros.".format(MODELS_VARIABLE, name)
        )
    if downloaded:
        message += " Downloaded here: {}; use one with {}=<name>.".format(", ".join(downloaded), MODEL_VARIABLE)
    raise LauncherError(message)


def build_command(binary, settings, model, mmproj):
    """
    The llama-server command line for the settings.

    Example: build_command("llama-server", load_settings(...), "model.gguf", "mmproj.gguf") ->
    ["llama-server", "--model", "model.gguf", "--mmproj", "mmproj.gguf", "--alias", "local", "--host", "127.0.0.1",
     "--port", "9931", "--ctx-size", "32768", "--parallel", "2", "--n-gpu-layers", "all", "--reasoning", "off",
     "--cache-ram", "1024", "--no-ui"]

    :param binary: path of llama-server
    :param settings: dict, see load_settings
    :param model: path of the model's GGUF
    :param mmproj: path of its vision projector's GGUF
    :return: list of str
    """
    command = [
        str(binary),
        "--model", str(model),
        "--mmproj", str(mmproj),
        "--alias", str(settings["alias"]),
        "--host", str(settings["host"]),
        "--port", str(settings["port"]),
        "--ctx-size", str(settings["context"]),
        "--parallel", str(settings["parallel"]),
        "--n-gpu-layers", str(settings["gpu_layers"]),
        "--reasoning", str(settings["reasoning"]),
        "--cache-ram", str(settings["cache_ram"]),
        "--no-ui",
    ]  # fmt: skip
    return command + [str(argument) for argument in settings["extra_arguments"]]
