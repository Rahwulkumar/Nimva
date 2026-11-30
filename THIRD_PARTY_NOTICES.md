# Third-party notices

## Speech model

- [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) was created by NVIDIA Corporation and is licensed under [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). This app downloads an ONNX-format, int8-quantized conversion of that model distributed by the sherpa-onnx project. The converted package differs from NVIDIA's original model distribution. Neither the model nor its weights are included in this repository.

## Runtime dependencies

Dependencies are installed separately; see `requirements.txt`. Their licences are separate from this project's MIT licence:

- [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx): Apache License 2.0.
- [Qt for Python / PySide6](https://doc.qt.io/qtforpython-6/): LGPLv3/GPLv3 and commercial options; Qt and its bundled components may have additional notices.
- [pynput](https://github.com/moses-palmer/pynput): LGPLv3.
- [python-sounddevice](https://github.com/spatialaudio/python-sounddevice): MIT; distributed binaries may include separately licensed components.
- [NumPy](https://numpy.org/) and [SciPy](https://scipy.org/): BSD-3-Clause for the core projects; binary distributions may include additional components and notices.

Consult the licences and bundled notices for the exact installed versions when redistributing the dependencies or an executable. This list identifies direct dependencies and is not a complete inventory of transitive or bundled components.

## Inspiration

Inspired by [Tenerife](https://tenerife.mykhaylo.dev/) by Mykhaylo Olefirenko. This is an independent project and is not the official Tenerife app.
