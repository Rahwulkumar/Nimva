<div align="center">
  <img src="assets/cover.png" alt="Nimva: local voice dictation for Windows" width="100%">
</div>

# Nimva

Dictate into a text field using local speech recognition. Nimva is a small Windows dictation app powered by NVIDIA Parakeet. **Nimva is a working name.**

- **Press F8** to start and stop recording, or choose **hold F8** to speak.
- **Transcribe locally** after the one-time model download.
- **Paste into your active app** automatically, with a compact floating indicator.
- **Choose a companion**: a capybara, cat or corgi that reacts while you speak.

## Getting started

You need Windows, a microphone and [64-bit Python 3.11](https://www.python.org/downloads/) with the Python Launcher installed.

1. Download this repository as a ZIP using **Code → Download ZIP**, then extract it.
2. Open the extracted folder and run **`Download-Model.bat`**. Wait for “Model installed.” The one-time download is about 465 MiB. If you previously installed the prototype model, it can reuse it.
3. Run **`Start.bat`**. Wait for the Nimva notification to say **Ready**.
4. Click a text field, press **F8**, speak, then press **F8** again. The text will be transcribed and pasted.

The notch briefly says **Listening**, then leaves just your companion visible while you speak. It reappears while transcribing or if something goes wrong, then hides when idle. Right-click the app icon in the system tray to switch recording modes, choose **Companion**, or quit. Choose **None** to hide the companion.

### Desktop shortcut

After starting the app once, quit it from the tray and run **`Build-Exe.bat`**. The script builds `dist\Nimva\Nimva.exe` and attempts to create a desktop shortcut. Keep the `dist\Nimva` folder together. There is currently **no prebuilt executable** in this repository.

## Good to know

- Internet is needed to download the model and install dependencies. Transcription is performed locally after setup.
- Dictated text replaces your clipboard contents. F8 is also sent to the active application and may trigger its shortcuts.
- Pasting can fail in elevated apps, and changing focus may prevent the paste. Check the result before relying on it.
- The newer interface, press-to-record mode and executable build have not yet been fully tested on Windows. The previous hold-to-talk prototype has been used on Windows.

## Credits

Made by Rahul Kumar with AI assistance. Inspired by [Tenerife](https://tenerife.mykhaylo.dev/) by Mykhaylo Olefirenko. Speech recognition uses [NVIDIA Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) via [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx). See [third-party notices](THIRD_PARTY_NOTICES.md).

The application source is available under the [MIT licence](LICENSE). Third-party components have their own licences.
