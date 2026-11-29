# Encendido del teclado al entrar en KDE

Para el Acer Nitro AN515-58 y el kernel CachyOS `7.3.6-3-cachyos`. En el portátil se han observado tanto el pulso de ocho segundos como la iluminación sostenida tras el primer encendido del instalador. Esta integración inicia el encendido al entrar en la sesión gráfica de la cuenta que la instala. Usa rojo estático si el teclado estaba en modo estático. Si partía de un efecto dinámico, usa el efecto de respiración rojo de la prueba para preservar los colores de las zonas.

## Instalar

Descarga el ZIP **nitro-rgb-kde.zip** de la publicación, verifica la suma SHA-256 publicada, extráelo y abre una terminal en la carpeta `nitro-rgb-kde`. Ejecuta como usuario de KDE estos comandos en orden. [Descarga para KDE](https://github.com/TheTwo69/Nitro-Control-Temp/releases/tag/rgb-kde-v1)

```sh
sha256sum -c --quiet SHA256SUMS
python3 -I sesion.py --dry-run
python3 -I sesion.py --install
```

La vista previa consulta la sesión del escritorio, el modelo, el kernel y el controlador. La instalación pide sudo para copiar el módulo y los programas a `/usr/local/lib/nitro-rgb-login/`, colocar las unidades de systemd y autorizar mediante polkit el inicio de una unidad de sistema específica para esta cuenta. Se prueba el servicio en la sesión actual antes de habilitarlo para las siguientes. En cada ejecución comprueba la sesión gráfica local activa, guarda el primer estado RGB recuperable, releva brevemente al controlador Acer, verifica el color y recarga `acer_wmi`. Los atajos y tacómetros de Acer pueden dejar de responder durante ese breve relevo. El temporizador de inactividad sigue bajo el control del firmware.

## Elegir el color

Con el complemento instalado, actualiza Nitro Native a 0.1.2 y abre **Controles → Color del teclado → Elegir color…**. Tras confirmar, la aplicación guarda en la copia protegida del complemento el nuevo color para futuros inicios de sesión. Las instalaciones anteriores usan rojo hasta la primera selección. El paquete actualiza la ejecución de la unidad de KDE mediante un archivo de configuración de systemd y conserva el módulo ya instalado. [Aplicación para CachyOS](https://github.com/TheTwo69/Nitro-Control-Temp/releases/tag/v0.1.2)

## Comprobar en el portátil

1. Tras instalar, espera más de ocho segundos y observa si vuelve el controlador original. Guarda el trabajo, cierra la sesión y entra otra vez en KDE para comprobar el encendido automático.
2. Estos comandos consultan el estado de la configuración, el controlador y el registro de la operación.

```sh
systemctl --user is-enabled nitro-rgb-login.service
readlink -f /sys/bus/platform/devices/acer-wmi/driver/module
journalctl -b -u nitro-rgb-login.service --no-pager -n 30
```

Se espera `enabled`, una ruta terminada en `/acer_wmi` y la confirmación del firmware en el registro. La prueba visual confirma si la luz continuó encendida después de recargar el controlador.

## Desactivar o desinstalar

Para desactivar futuros encendidos, ejecuta desde cualquier carpeta:

```sh
python3 -I /usr/local/lib/nitro-rgb-login/sesion.py --disable
```

Para desactivar, restaurar la primera copia RGB y quitar la integración:

```sh
python3 -I /usr/local/lib/nitro-rgb-login/sesion.py --uninstall
```

La copia RGB se almacena en `/var/lib/nitro-rgb-login/original.json`. Si cambia el kernel, la condición de systemd omite el encendido y la desinstalación conserva la copia para el kernel compatible. Si cambia la BIOS, la aplicación evita restaurar valores de otra versión. Una operación interrumpida deja el estado temporal en `/run/nitro-rgb-temporal/`. La opción `python3 -I /usr/local/lib/nitro-rgb-login/prueba.py --recover` reintenta la recuperación del controlador.

## Fuentes y pruebas

El ZIP incluye los scripts, el código del módulo compilado, las licencias, el parche y las pruebas con hardware simulado. Su módulo tiene la misma huella SHA-256 que el del pulso comprobado en este portátil. El archivo README.md del ensayo documenta cómo reproducir la compilación. Para ejecutar las pruebas usa `python3 -m unittest discover -v` en la carpeta extraída.
