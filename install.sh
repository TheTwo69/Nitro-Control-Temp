#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
case "${1:---dry-run}" in
    --dry-run)
        echo 'Vista previa: makepkg construirá nitro-native para CachyOS y pacman gestionará los archivos.'
        echo 'Se incluyen el servicio D-Bus, polkit y el lanzador. El instalador no carga módulos ni aplica perfiles.'
        /usr/bin/python3 -m unittest discover -s tests -p test_core.py -q
        ;;
    --build|--install)
        if (( EUID == 0 )); then echo 'Ejecuta makepkg con tu usuario habitual.' >&2; exit 1; fi
        command -v makepkg >/dev/null || { echo 'Falta makepkg (pacman/base-devel).' >&2; exit 1; }
        if [[ $1 == --build ]]; then exec makepkg -s; else exec makepkg -si; fi
        ;;
    --stage)
        dest=${2:?Falta el destino de empaquetado}
        [[ $dest == /* && $(realpath -m -- "$dest") != / ]] || exit 2
        install -d "$dest/usr/lib/nitro-native/nitronative"
        install -m644 nitronative/*.py nitronative/*.qml "$dest/usr/lib/nitro-native/nitronative/"
        install -Dm644 pruebas/teclado/prueba.py "$dest/usr/lib/nitro-native/rgb/prueba.py"
        install -Dm755 pruebas/teclado/sesion.py "$dest/usr/lib/nitro-native/rgb/sesion.py"
        install -Dm644 packaging/nitro-rgb-color.conf "$dest/usr/lib/systemd/system/nitro-rgb-login.service.d/20-nitro-native-color.conf"
        install -Dm644 packaging/service.py "$dest/usr/lib/nitro-native/service.py"
        for tool in nitro-native nitrosensectl; do install -Dm755 "bin/$tool" "$dest/usr/bin/$tool"; done
        install -Dm644 packaging/nitro-native.service "$dest/usr/lib/systemd/system/nitro-native.service"
        install -Dm644 packaging/nitro-native-events.service "$dest/usr/lib/systemd/user/nitro-native-events.service"
        install -Dm644 packaging/80-nitro-native.rules "$dest/usr/lib/udev/rules.d/80-nitro-native.rules"
        p=io.github.NitroNative.Control1
        install -Dm644 "packaging/$p.conf" "$dest/usr/share/dbus-1/system.d/$p.conf"
        install -Dm644 "packaging/$p.service" "$dest/usr/share/dbus-1/system-services/$p.service"
        install -Dm644 packaging/io.github.nitronative.policy "$dest/usr/share/polkit-1/actions/io.github.nitronative.policy"
        install -Dm644 packaging/io.github.NitroNative.desktop "$dest/usr/share/applications/io.github.NitroNative.desktop"
        install -Dm644 packaging/io.github.NitroNative.svg "$dest/usr/share/icons/hicolor/scalable/apps/io.github.NitroNative.svg"
        install -Dm644 README.md "$dest/usr/share/doc/nitro-native/README.md"
        install -d "$dest/usr/share/doc/nitro-native/docs"
        install -m644 docs/*.md "$dest/usr/share/doc/nitro-native/docs/"
        install -Dm644 LICENSE "$dest/usr/share/licenses/nitro-native/LICENSE"
        ;;
    *) echo 'Uso: ./install.sh --dry-run | --build | --install | --stage DESTINO' >&2; exit 2;;
esac
