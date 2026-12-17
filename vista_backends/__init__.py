"""Inference backends for VISTA (Ollama by default; MindRouter optional).

VISTA itself never calls an LLM. This package only produces mapping proposals for experiments.
It is separate from the frozen VISTA v2 code (src/vista, prompts/, configs/) and does not change it.

Command line: python -m vista_backends {check,infer,evaluate} --help
Python:       from vista_backends.client import load_backend, BackendClient
"""
