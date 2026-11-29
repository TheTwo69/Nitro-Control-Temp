#!/usr/bin/env bash
set -euo pipefail
if [[ ${1:---dry-run} != --remove ]]; then
    echo 'Vista previa: detener eventos y servicio y quitar nitro-native con pacman. Se conservan la copia y los perfiles.'
    echo 'Para volver al estado guardado antes de desinstalar: nitrosensectl restore --dry-run'
    exit 0
fi
systemctl --user disable --now nitro-native-events.service || true
sudo systemctl disable --now nitro-native.service
sudo pacman -R nitro-native
