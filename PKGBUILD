pkgname=nitro-native
pkgver=0.1.2
pkgrel=1
pkgdesc='Monitor nativo y control por capacidades para el Acer Nitro AN515-58'
arch=('any')
license=('MIT')
depends=('python' 'python-gobject' 'pyside6' 'qt6-declarative' 'polkit' 'dbus' 'systemd')
optdepends=('nvidia-utils: telemetría de la GPU NVIDIA')
checkdepends=('dbus')
source=()
sha256sums=()

prepare() {
    # This PKGBUILD builds the local source directory distributed together with it.
    mkdir -p "$srcdir/nitro-native"
    cp -R "$startdir"/{bin,nitronative,packaging,tests,docs,pruebas,install.sh,README.md,LICENSE} "$srcdir/nitro-native/"
}

check() {
    cd "$srcdir/nitro-native"
    PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -m unittest discover -s tests -v
}

package() {
    cd "$srcdir/nitro-native"
    bash install.sh --stage "$pkgdir"
}
