# llama_server_ros

[llama.cpp](https://github.com/ggml-org/llama.cpp)'s `llama-server` for the robot: a model server that answers
OpenAI-compatible chat completions with images and JSON-schema output, keeping one model loaded on the GPU. The
robot's planner and VLM tools reach it through [llm_client](https://github.com/tue-robotics/llm_client) (its
`model_server` backends).

What the package does:

- **Builds** a pinned llama.cpp release (the package version, source checked by SHA256), with CUDA when the CUDA
  toolkit is found (as `yolo_onnx_ros` and `sam_onnx_ros` look for it; `-Dllama_server_ros_CUDA_ENABLED=OFF` for the
  CPU), for the GPU of the machine that builds it (`llama_server_ros_CUDA_ARCHITECTURES`, default `native`). With the
  toolkit but no GPU answering (CI's CUDA image, a broken driver) it compiles for our GPUs, 8.6 and 8.9. Without the
  toolkit it builds for the CPU (slow). Only `llama-server` is built, without its web page and without download
  support. In CI (`CI=true`) no model is downloaded.
- **Downloads** the models of this machine once, from Hugging Face, pinned by revision and SHA256, into
  `<workspace>/build/llama_server_ros/resources/<name>/model.gguf` and `mmproj.gguf` (the vision projector). A file
  that is there with the right SHA256 is not downloaded again.
- **Starts** the server with a robot's settings (`start_llama_server`), and **checks** it (`check_model_server`).

## Models

The catalogue is [cmake/models.cmake](cmake/models.cmake): Q4_K_M weights with an F16 vision projector.

| Name | Model | Download | For |
|---|---|---|---|
| `qwen3.5-0.8b` | Qwen3.5 0.8B | 0.7 GB | development machines (4 GB GPU); the default |
| `qwen3.5-4b` | Qwen3.5 4B | 3.4 GB | HERO2 candidate |
| `qwen3.5-9b` | Qwen3.5 9B | 6.6 GB | HERO2 candidate |
| `qwen3-vl-4b` | Qwen3-VL 4B Instruct | 3.3 GB | HERO2 candidate |
| `gemma-4-e4b` | Gemma 4 E4B | 6.0 GB | HERO2 candidate |

Which ones a machine downloads: `LLAMA_SERVER_ROS_MODELS` (names separated by spaces, commas or `;`), set by the
machine's tue-env target (HERO2: the candidates), or `-DLLAMA_SERVER_ROS_MODELS=...` for that one configure; default `qwen3.5-0.8b`, and an
empty list downloads nothing. After changing it:

```bash
tue-make --force-cmake llama_server_ros
```

To add a model, see the top of `cmake/models.cmake`.

## Running

The robot's settings are `<robot>_bringup/parameters/llm/llm_model_server.yaml` (model, alias, host, port, context,
parallel requests, GPU layers, reasoning; see `src/llama_server_ros/launcher.py`). HERO starts the server on HERO2
with its bringup; elsewhere, e.g. in simulation:

```bash
roslaunch robot_launch_files llm_model_server.launch
LLAMA_SERVER_ROS_MODEL=qwen3.5-0.8b roslaunch robot_launch_files llm_model_server.launch   # another downloaded model
rosrun llama_server_ros check_model_server --wait 120    # ready: models local, context ... tokens per request, vision yes
```

`start_llama_server --config <file> --dry-run` prints the command it would run. When the model is not downloaded the
launcher says which models are and how to download this one.

Then `LLM_PROFILE=local` makes llm_client's jobs use it, e.g.
`LLM_PROFILE=local rosrun action_server llm_smoke_test.py --ping`.

## Tests

`catkin_test_results` after `tue-make llama_server_ros` and its tests, or `PYTHONPATH=src python3 -m pytest test`.
They need neither a GPU nor a model: the settings, the command line, the model lookup, the health check (with a fake
server) and that every model of the catalogue is pinned.
