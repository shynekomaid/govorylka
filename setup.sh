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

# text to the phone by sound: ggwave (MIT), built from its source, 96 KB
if [ "${1:-}" != --no-voice ] && ! piper/venv/bin/python -c 'import ggwave' 2>/dev/null; then
  T=$(mktemp -d); trap 'rm -rf beeper.new "$T"' EXIT
  ask() { piper/venv/bin/python -c "import sysconfig; print(sysconfig.$1)"; }
  if command -v g++ >/dev/null && curl -fsSL -o "$T/g.tar.gz" https://files.pythonhosted.org/packages/source/g/ggwave/ggwave-0.4.3.tar.gz \
     && echo "8699244804231eed6e7c1e0a7fa5bd1c7b495c32ea735f65690b896180cfbfac  $T/g.tar.gz" | sha256sum -c \
     && tar -xzf "$T/g.tar.gz" -C "$T" && cd "$T/ggwave-0.4.3" && G=$PWD && cd - >/dev/null \
     && g++ -O2 -std=c++11 -shared -fPIC -w -I"$(ask 'get_path("include")')" -I"$G/ggwave/include" -I"$G/ggwave/include/ggwave" \
        -o "$T/out.so" "$G/ggwave.bycython.cpp" "$G/ggwave/src/ggwave.cpp"; then
    mv "$T/out.so" "$(ask 'get_path("platlib")')/ggwave$(ask 'get_config_var("EXT_SUFFIX")')"
  else echo "ggwave не зібрався: усе працює, крім тексту на телефон"; fi
fi
echo "Готово. Запуск: ./govorylka.sh"
