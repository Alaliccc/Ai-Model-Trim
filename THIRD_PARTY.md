# Other people's work

This repository contains its own code and one small file of others, marked below. The rest is included in the ready-to-use Windows ZIP, or downloaded on the user's computer when you start from the source code. It keeps its own license.

| What | Used for | License |
|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp) b13565, The ggml authors | The tools that measure, compress and run models | MIT. The text comes with the download. |
| NVIDIA CUDA runtime files, from the same llama.cpp release page | Graphics card support (only with an NVIDIA card) | NVIDIA CUDA Toolkit EULA |
| [Python](https://www.python.org) 3.12, built by [python-build-standalone](https://github.com/astral-sh/python-build-standalone) | Runs the app (only inside the Windows ZIP) | PSF License, plus the licenses of parts it includes |
| [gguf](https://pypi.org/project/gguf/) 0.19.0 | Reading and writing model files | MIT |
| The gpt-oss chat format (`app/formats/gpt-oss.jinja`), by [OpenAI](https://huggingface.co/openai/gpt-oss-120b), copied from llama.cpp | Tests gpt-oss files that have no chat format inside. Part of this repository | Apache-2.0 |
| [NumPy](https://numpy.org) | Fast copying of model data | BSD-3-Clause, plus the licenses of parts it includes |
| [tqdm](https://pypi.org/project/tqdm/) and [PyYAML](https://pyyaml.org) | Needed by gguf | MPL-2.0 and MIT; MIT |

## Example texts

Downloaded from Hugging Face when a job is used for the first time. Licenses as shown on the dataset pages in December 2026.

| Dataset | Job | License |
|---|---|---|
| [HuggingFaceH4/ultrachat_200k](https://huggingface.co/datasets/HuggingFaceH4/ultrachat_200k) | Brain | MIT |
| [openai/gsm8k](https://huggingface.co/datasets/openai/gsm8k) | Brain | MIT |
| [theblackcat102/evol-codealpaca-v1](https://huggingface.co/datasets/theblackcat102/evol-codealpaca-v1) | Coder, Installer | Apache-2.0 |
| [abisee/cnn_dailymail](https://huggingface.co/datasets/abisee/cnn_dailymail) | Researcher | Apache-2.0 |
| [NousResearch/hermes-function-calling-v1](https://huggingface.co/datasets/NousResearch/hermes-function-calling-v1) | Hand | Apache-2.0 |

