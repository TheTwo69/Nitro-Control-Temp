# Iluminación en el Nitro AN515-58 con CachyOS 7.3.6-3

En el equipo consultado se comprobó que está cargado `acer_wmi`, que el GUID WMI de juegos está presente y que la tabla SMBIOS OEM 171 contiene el indicador RGB que busca NitroSense. El usuario informa que los atajos de brillo no encienden las teclas. No aparece ningún LED de teclado ni los atributos `four_zone_mode` y `per_zone_mode`. En la prueba temporal el usuario observó que el teclado se encendió durante ocho segundos. Tras instalar la integración de KDE y aplicar el encendido, el usuario confirmó que la luz permaneció encendida más de ocho segundos.

## Encendido al iniciar sesión en KDE

Usa el paquete **Nitro RGB para KDE** y su instalador `sesion.py`. Guarda el estado inicial, aplica el rojo de la prueba, comprueba el valor que devuelve el firmware y recarga `acer_wmi`. El inicio automático se habilita en la cuenta que lo instala. [Instalación y desactivación](../pruebas/teclado/SESION.md)

## Ensayo temporal preparado

El ZIP incluye el módulo compilado para esta versión, su código fuente, las pruebas y el lanzador. Al autorizar la prueba se releva temporalmente a acer_wmi, se guardan los valores RGB legibles y se intenta un pulso rojo de ocho segundos. Se comprueba el retorno al controlador original. Este módulo de prueba omite la restauración automática de perfiles térmicos y de ventilación de Linuwu-Sense y el guardado automático del estado al descargarlo.

**SHA-256 del ZIP** `c52a7f6f4d526f9c41ede5f46e79f38a29c746b8b58c56d828c4a339468d4052`. [Descargar prueba](https://raw.githubusercontent.com/TheTwo69/Nitro-Control-Temp/5526b65a5c9c009dca738e09c92ad6640d270172/descargas/nitro-rgb-temporal.zip) · [Instrucciones](../pruebas/teclado/README.md)

## Compatibilidad del controlador comunitario

Linuwu-Sense declara para este modelo `.four_zone_kb` y `.an515_58_rgb_fix`. Compilé el código fijado en `4483b6c38b9bb963ac9ada9ca476578e0c63cc08` con las cabeceras oficiales de CachyOS x86_64_v3 `7.3.6-3`, LLVM/Clang 23.1.5 y Kbuild. El resultado pasó por MODPOST, enlazado y generación de BTF. La sección `.modinfo` identifica `linuwu_sense` y `vermagic=7.3.6-3-cachyos SMP preempt mod_unload`. La compilación se verificó en un entorno aislado. El pulso visible confirma que el portátil aceptó el módulo temporal de esa prueba. La restauración del perfil y del controlador se comprueba en el registro de cada ejecución. [Código revisado](https://github.com/0x7375646F/Linuwu-Sense/blob/4483b6c38b9bb963ac9ada9ca476578e0c63cc08/src/linuwu_sense.c)

Para reproducir únicamente la compilación en una terminal Bash, con las cabeceras correspondientes al kernel en ejecución y las herramientas LLVM ya instaladas, usa este bloque. Solo crea archivos en un directorio temporal. No requiere sudo. No usa los objetivos de instalación del proyecto.

```bash
(
    set -eu
    test -r "/usr/lib/modules/$(uname -r)/build/Makefile"
    build_dir=$(mktemp -d)
    cd "$build_dir"
    curl -fLsS -o linuwu_sense.c https://raw.githubusercontent.com/0x7375646F/Linuwu-Sense/4483b6c38b9bb963ac9ada9ca476578e0c63cc08/src/linuwu_sense.c
    printf '%s  %s\n' 6d0fa7cabe1897871fb239144de6ce85f954b711773e49ef1216b660b1c2ce04 linuwu_sense.c | sha256sum -c -
    printf '%s\n' 'obj-m := linuwu_sense.o' > Kbuild
    make -C "/usr/lib/modules/$(uname -r)/build" M="$PWD" LLVM=1 modules
    modinfo -F vermagic ./linuwu_sense.ko
    printf 'Módulo de prueba en %s\n' "$PWD"
)
```

Cargar este módulo completo requiere reemplazar temporalmente al controlador de plataforma que proporciona los perfiles y los tacómetros. Para el AN515-58, la ruta de inicialización Nitro v4 también intenta restaurar el perfil térmico y el ajuste de ambos ventiladores al cargar. El instalador del proyecto configura DKMS y hace cambios persistentes. El código compilado aquí queda fuera de la instalación de Nitro Native.
