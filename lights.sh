#!/bin/bash
# Lets this user switch the keyboard lamps (Num, Caps, Scroll), nothing else. Until the next boot or replugging.
set -euo pipefail
shopt -s nullglob
F=(/sys/class/leds/*::numlock/brightness /sys/class/leds/*::capslock/brightness /sys/class/leds/*::scrolllock/brightness)
[ ${#F[@]} -gt 0 ] || { echo "Лампочок на клавіатурі не видно"; exit 1; }
echo "Дозвіл на лампочки клавіатури, тут потрібен пароль:"
sudo chown "$(id -un)" "${F[@]}"
echo "Готово, до перезавантаження. Онови сторінку й увімкни світломузику"
