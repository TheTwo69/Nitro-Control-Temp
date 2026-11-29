# Iluminación en el Nitro AN515-58 con CachyOS 7.3.6-3

En el equipo consultado se comprobó que está cargado `acer_wmi`, que el GUID WMI de juegos está presente y que la tabla SMBIOS OEM 171 contiene el indicador RGB que busca NitroSense. El usuario informa que los atajos de brillo no encienden las teclas. No aparece ningún LED de teclado ni los atributos `four_zone_mode` y `per_zone_mode`. El indicador confirma lo que anuncia el firmware. La emisión de luz requiere una prueba visual.

## Compatibilidad del controlador comunitario

Linuwu-Sense declara para este modelo `.four_zone_kb` y `.an515_58_rgb_fix`. Compilé el código fijado en `4483b6c38b9bb963ac9ada9ca476578e0c63cc08` con las cabeceras oficiales de CachyOS x86_64_v3 `7.3.6-3`, LLVM/Clang 23.1.5 y Kbuild. El resultado pasó por MODPOST, enlazado y generación de BTF. La sección `.modinfo` identifica `linuwu_sense` y `vermagic=7.3.6-3-cachyos SMP preempt mod_unload`. La compilación se verificó en un entorno aislado. Carga, firma aceptada por el portátil, luz física y restauración requieren comprobación local. [Código revisado](https://github.com/0x7375646F/Linuwu-Sense/blob/4483b6c38b9bb963ac9ada9ca476578e0c63cc08/src/linuwu_sense.c)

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
