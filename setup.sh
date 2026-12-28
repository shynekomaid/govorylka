#!/bin/bash
# One-time setup: build the beeper program, let it use the beeper, download the voice (about 160 MB).
#   ./setup.sh            everything
#   ./setup.sh --no-voice without the download: the espeak-ng robot speaks, if it is installed
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
for c in gcc ffmpeg curl setcap; do command -v $c >/dev/null || { echo "Нема $c, встанови його"; exit 1; }; done

# the old program stays in place until the new one has its permission
trap 'rm -f beeper.new' EXIT
gcc -O2 -Wall -o beeper.new beeper.c -lm
echo "Дозвіл на пищик (порти 0x42, 0x43, 0x61), тут потрібен пароль:"
sudo setcap cap_sys_rawio,cap_sys_nice+ep beeper.new
mv beeper.new beeper

if [ "${1:-}" != --no-voice ]; then
  mkdir -p piper/voice
  if [ ! -x piper/venv/bin/piper ]; then
    if command -v uv >/dev/null; then
      uv venv piper/venv && uv pip install --python piper/venv/bin/python piper-tts==1.9.2
    else
      python3 -m venv piper/venv && piper/venv/bin/pip install piper-tts==1.9.2
    fi
  fi
  URL=https://huggingface.co/rhasspy/piper-voices/resolve/main/uk/uk_UA/ukrainian_tts/medium/uk_UA-ukrainian_tts-medium.onnx
  [ -f piper/voice/uk.onnx.json ] || curl -fL -o piper/voice/uk.onnx.json "$URL.json"
  [ -f piper/voice/uk.onnx ] || { curl -fL -o piper/voice/uk.part "$URL"
    echo "7920419ac5f6fd8b6450520f24b52ed5a319cb53dd018fbcd71c9e079cbac84f  piper/voice/uk.part" | sha256sum -c
    mv piper/voice/uk.part piper/voice/uk.onnx; }
fi
echo "Готово. Запуск: ./govorylka.sh"
