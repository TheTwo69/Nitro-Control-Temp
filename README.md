# Nitro Native 0.1.2

Centro de control nativo para el **Acer Nitro 5 AN515-58** en **CachyOS y KDE Wayland**. La GUI Qt 6/QML y `nitrosensectl` funcionan como usuario. El servicio de sistema usa D-Bus y polkit para los cambios. El paquete contiene código propio y ningún binario, imagen o INI de Acer.

## Qué funciona

| Función | Implementación | Evidencia en tu portátil |
| --- | --- | --- |
| Tacómetros 1 y 2 | Detección por nombre hwmon, lecturas en RPM y gráfica. | 2027 y 2097 RPM en la captura. Las etiquetas se conservan por canal. |
| Modos del firmware | Lectura, simulación, aplicación autorizada y restauración. Mapeo Eco, Silencioso, Equilibrado, Rendimiento y Turbo para acer-wmi v4. | Cinco opciones y modo actual equilibrado confirmados. El cambio físico está pendiente. |
| Telemetría | Temperatura y carga CPU, frecuencia media de las políticas, RAM usada/total, NVIDIA por NVML opcional o nvidia-smi. Reloj Intel si está expuesto en DRM. Historial de 90 muestras en memoria, °C/°F y bandeja. | Detectados coretemp, i915 y nvidia. Valores de carga, frecuencia y temperatura de la aplicación pendientes de contraste. |
| Auto y Máximo por ventilador | Solo si el controlador Acer devuelve un modo 0 o 2 recuperable y RPM legibles. El cambio se comprueba por relectura. | Ambos modos devolvieron ENXIO. Controles desactivados en esa condición. |
| Brillo, cuatro zonas y efectos | Brillo con un LED Acer de teclado identificado. Con Linuwu ya instalado, backend de cuatro zonas con retransmisión y lectura del estado activo. Colores predeterminados a partir de tus INI. | Ningún LED de teclado en la captura. Variante y efectos sin verificar. |
| Batería, carga USB en apagado, timeout de luz, LCD overdrive y arranque | Atributos publicados bajo nitro_sense con valores legibles y admitidos. Fin de carga genérico al 80 o 100 % si BAT0/BAT1 devuelve uno de esos estados. | Interfaces pendientes. No se fuerza la carga de controladores. |
| Perfiles guardados | CLI para nombres y ajustes múltiples, enlaces de sesión, alimentación y juegos. GUI para guardar el modo actual. | Ensayo simulado. El escritorio puede solicitar polkit en una automatización real. |
| Tecla Nitro, Sticky Keys y otros atajos | Acceso desde la GUI a Accesibilidad y Atajos de KDE. Asigna un atajo a `nitro-native` si la tecla genera un evento. | Evento, bloqueo de Super y colores de grupos sin validar. |
| GPU OC y PL1/PL2 | Identificación exacta de PCI y valores sugeridos por Acer, lectura opcional de los rangos NVML y de restricciones RAPL. | Coincidencia exacta de la RTX confirmada. Escritura de offsets o de vatios no implementada. |

Las curvas manuales por temperatura necesitarían un modo PWM recuperable y una garantía de retorno a firmware al perder un sensor o el servicio. Esos requisitos físicos siguen abiertos. El límite térmico local para **subir** a Rendimiento/Turbo es 90 °C con sensor válido, alimentación externa y al menos 40 % de batería. El firmware conserva la regulación de RPM. La aplicación no permite escribir RPM arbitrarias, voltajes, puertos EC ni registros. La lectura del tacómetro no autoriza control manual.

**Fuera del perfil del modelo:** tercer ventilador, RGB por tecla y perfiles de OC de CPU. Los efectos de audio propietarios, las macros globales, MUX, indicadores de color Nitro/Turbo, sincronización con juegos de Planet9 y los clientes o actualizadores de Windows tampoco forman parte de esta versión. Para audio hay presets en PipeWire/EasyEffects. Para aplicaciones y actualizaciones se usa pacman. Planet9 puede abrirse en el navegador. El [informe técnico](docs/analisis.md) distingue las funciones del paquete Windows de los controles que realmente presenta esta versión.

## Cambiar el color del teclado

Abre **Nitro Native → Controles → Color del teclado → Elegir color…**. Selecciona un color RGB, revisa la vista previa y pulsa **Aplicar**. La muestra indica el último color elegido desde esa cuenta. En modo `--dry-run` puedes probar el selector y la vista previa.

En el Nitro AN515-58 con el complemento de inicio de KDE instalado, la aplicación reutiliza el módulo de `7.3.6-3-cachyos`, pide autorización mediante polkit, comprueba el color por relectura y vuelve a cargar `acer_wmi`. Conserva el color confirmado para el siguiente inicio de sesión. Aplica un color a todo el teclado y mantiene la distinción del complemento entre modo estático y respiración. La copia original sigue disponible para desinstalar el complemento. También se pueden seleccionar colores con los controles RGB de cuatro zonas que exponga directamente Linux. [Descargar la aplicación 0.1.2](https://github.com/TheTwo69/Nitro-Control-Temp/releases/tag/v0.1.2)

## Encender el teclado al entrar en KDE

Hay un complemento opcional para el AN515-58 con `7.3.6-3-cachyos`. El usuario verificó el encendido físico de ocho segundos con este módulo. La instalación para la sesión usa la misma versión y devuelve el control a `acer_wmi` al terminar. [Instrucciones del complemento](pruebas/teclado/SESION.md)

## Si el teclado está apagado

Desde el código fuente puedes consultar el teclado físico con Python. Funciona antes de instalar la aplicación, incluso sin Qt ni D-Bus.

```sh
python3 nitronative/keyboard.py
```

Si tienes instalada la versión 0.1.2, usa `nitrosensectl keyboard diagnose`. La salida indica el controlador, los LED de teclado y los atributos de cuatro zonas que devolvieron datos. El GUID de juegos y el indicador RGB del firmware son pistas de identificación. Para encender el teclado desde Linux hace falta una interfaz de luz disponible.

En **Controles → Encender teclado…** puedes previsualizar los cambios. En la terminal usa primero `nitrosensectl keyboard on --dry-run`. Si el plan muestra los valores esperados, `nitrosensectl keyboard on --apply` solicita autorización y relee el estado. La operación usa el LED de brillo Acer, las cuatro zonas LED multicolor con canales RGB o la interfaz de Linuwu-Sense, según lo que exponga el controlador. Para un teclado negro con cuatro zonas de Linuwu usa rojo al 100 %. Para las zonas LED nativas usa al menos la mitad del brillo y da color rojo a las zonas negras. Los colores ya visibles se conservan. El encendido funciona sin importar ningún INI. Para volver a la copia anterior de los controles modificados, previsualiza `nitrosensectl restore --dry-run` y revisa la lista antes de aplicar con `--apply`.

Si ambas interfaces faltan y tampoco responde el atajo de aumento de luz, comprueba si las teclas se iluminan al encender el portátil, antes de entrar en KDE. El controlador de Linux 7.3 publicado por upstream carece de las cuatro zonas LED. El parche propuesto para este modelo y Linuwu-Sense implementan dos interfaces distintas. La compatibilidad del módulo comunitario con la compilación exacta de CachyOS y la variante física de teclado requiere verificación. [Linux 7.3](https://github.com/torvalds/linux/blob/v7.3/drivers/platform/x86/acer-wmi.c) · [Parche de cuatro zonas](https://lkml.iu.edu/2611.1/21570.html) · [Linuwu-Sense](https://github.com/0x7375646F/Linuwu-Sense/tree/4483b6c38b9bb963ac9ada9ca476578e0c63cc08)

## Primer inicio en CachyOS

Extrae el ZIP de **Nitro Native** y abre una terminal dentro de la carpeta `nitro-native-0.1.2`, donde verás `PKGBUILD` e `install.sh`. Si el extractor no conserva el bit ejecutable puedes llamar a los scripts con `bash`.

1. Revisa el plan y ejecuta las pruebas de hardware simulado. Funciona con Python 3, sin instalar el paquete.

   ```sh
   bash install.sh --dry-run
   /usr/bin/python3 bin/nitrosensectl --demo status
   ```

2. Si ya dispones de PySide6, puedes abrir la GUI en simulación desde el código fuente. Para instalar, comprueba que dispones de un sistema CachyOS actualizado y de las herramientas de construcción. Si faltan, instala `base-devel` con pacman. Ejecuta makepkg con tu usuario habitual. El instalador pide autorización a través de pacman para dependencias y paquete.

   ```sh
   /usr/bin/python3 bin/nitro-native --demo --dry-run
   bash install.sh --install
   ```

   Si eliges el paquete preconstruido incluido en la distribución, comprueba primero que has recibido el archivo esperado con `sha256sum -c SHA256SUMS` desde la carpeta que incluye ese archivo. Puedes instalar el paquete con `sudo pacman -U ./nitro-native-0.1.2-1-any.pkg.tar.zst` desde esa misma carpeta. Usa una sola vía de instalación.

3. Abre el monitor sobre tu equipo con las escrituras deshabilitadas. D-Bus activa el servicio de sistema bajo demanda. También puedes iniciar la aplicación desde el menú de KDE.

   ```sh
   nitro-native --dry-run
   nitrosensectl status
   nitrosensectl set profile=quiet --dry-run
   ```

4. Importa los INI de tu ZIP original si quieres usar sus valores. Sustituye la ruta de ejemplo. El importador selecciona por DMI y lee tres entradas limitadas por tamaño. Los datos resultantes quedan en tu cuenta.

   ```sh
   nitrosensectl import-ini "/ruta/Nitro Sense_Acer_3.01.3056_W11x64_A.zip"
   nitrosensectl status
   ```

En la GUI normal, «Previsualizar» muestra el valor anterior y el propuesto. «Aplicar» solicita polkit. En una sesión iniciada con `--dry-run` solo está disponible la vista previa. Los perfiles de rendimiento se aplican al proveedor acer-wmi identificado. Otros gestores del escritorio podrían cambiar el perfil más adelante.

## CLI y restauración

Los resultados de la CLI usan JSON. Una métrica ausente se representa por `null`. Si el servicio no responde, `status` ofrece lectura local e indica la desconexión. `monitor` toma muestras consecutivas. El primer porcentaje instantáneo de CPU puede ser nulo hasta obtener un intervalo.

```sh
nitrosensectl monitor --interval 2 --count 10
nitrosensectl set profile=balanced --dry-run
nitrosensectl restore --dry-run
nitrosensectl save Trabajo profile=quiet
nitrosensectl presets
nitrosensectl preset Trabajo --dry-run
```

`--apply` habilita únicamente la operación indicada. Para volver al estado previo a los cambios de esta app, previsualiza `restore` y aplica con `nitrosensectl restore --apply`. El servicio mantiene la primera copia en `/var/lib/nitro-native/state.json`. Registra la intención antes de escribir y relee cada atributo. Si una operación múltiple falla intenta revertir los valores ya tocados. Si se interrumpe, deja la operación pendiente para restauración explícita. La copia se vincula a modelo y BIOS. La acción «Restaurar» recupera el estado guardado. Los INI carecen de un restablecimiento universal de fábrica.

Para iluminación compatible, la clave `lighting` acepta `zones:` con cuatro colores RGB hexadecimales sin almohadilla y el brillo de 0 a 100. Ejemplo de simulación de cambio sobre un **backend detectado**:

```sh
nitrosensectl set lighting=zones:ff0000,ff6600,00aaee,0044ff,60 --dry-run
nitrosensectl default-colors --dry-run
nitrosensectl set lighting=effect:1,4,60,0,255,0,0 --dry-run
```

Los siete campos de `effect` son modo, velocidad, brillo, dirección, rojo, verde y azul. Se admiten los modos 1 a 5 de Linuwu (respiración, neón, onda, desplazamiento y zoom), velocidad 0–9 y canales 0–255. Neón y onda requieren color cero. Onda y desplazamiento usan dirección 1 o 2, los otros modos 0. La restauración se refiere a la iluminación activa informada por el controlador. Una lectura inválida oculta la operación. Un teclado sin este backend sigue mostrando la telemetría del portátil.

## Inicio de sesión, corriente y juegos

Guarda perfiles y asócialos a `login`, `ac` o `battery`. Al iniciar, el servicio lee la regla de sesión y después la de la fuente actual. Un cambio de fuente aplica su propia regla. La unidad de usuario distribuida funciona inicialmente en simulación.

```sh
nitrosensectl save Bateria profile=low-power
nitrosensectl bind battery Bateria
nitrosensectl bind login Trabajo
systemctl --user enable --now nitro-native-events.service
journalctl --user -u nitro-native-events.service -b
```

Para habilitar las escrituras después de las pruebas, usa `systemctl --user edit nitro-native-events.service`. Bajo `[Service]`, añade una línea `ExecStart=` vacía y otra `ExecStart=/usr/bin/nitrosensectl autostart --apply`, luego reinicia esa unidad de usuario. Polkit sigue comprobando las operaciones. Un juego puede usar `nitrosensectl game --apply Trabajo -- /ruta/al/juego`. En opciones de lanzamiento de Steam se puede usar `nitrosensectl game --apply Trabajo -- %command%`. El comando sin `--apply` solo muestra el plan y no inicia el juego. El envoltorio espera a su proceso hijo y restaura los valores que siguen siendo los que aplicó. Para un juego que se desacopla del lanzador, configura como hijo el proceso que permanece abierto. No se inspeccionan procesos ajenos.

## Diagnóstico y desinstalación

```sh
nitrosensectl status
systemctl status nitro-native.service
journalctl -b -u nitro-native.service
journalctl --user -b -u nitro-native-events.service
journalctl -k -b -g 'acer|wmi|hwmon'
```

Los mensajes del kernel también pueden consultarse con `dmesg` si el sistema lo autoriza. Un error de lectura en `pwm*_enable` explica que el control esté desactivado aunque el ventilador gire. Si la dGPU está suspendida en runtime PM, el monitor evita despertarla para recoger métricas. Si no hay sesión gráfica con agente polkit, una escritura puede ser rechazada.

Para quitar el paquete, primero revisa si deseas recuperar el estado guardado. Después ejecuta `bash uninstall.sh --dry-run` y, si corresponde, `bash uninstall.sh --remove`. El script detiene las unidades y usa pacman. Conserva los datos de usuario en `~/.config/nitro-native` (o XDG_CONFIG_HOME) y la copia del servicio.

## Código y pruebas

- `nitronative/hardware.py` detecta capacidades y mantiene la copia de cambios. `bus.py` implementa D-Bus y polkit. El servicio rechaza rutas, valores y modelos no admitidos.
- `nitronative/sensors.py`, `catalog.py` y `presets.py` cubren telemetría, INI y automatización. `cli.py`, `gui.py` y `Main.qml` contienen los clientes.
- `tests/` incluye sysfs simulado, errores del proveedor, D-Bus privado, autorización polkit simulada y una prueba de la GUI Qt. Las dependencias completas están en el PKGBUILD.
- `packaging/` instala la unidad de sistema, unidad de usuario, activación y política D-Bus, polkit, regla udev y lanzador. La regla udev activa el servicio al detectar hwmon Acer y conserva los permisos del dispositivo.

Ejecuta la suite completa con `/usr/bin/python3 -m unittest discover -s tests -v` en la raíz del código. Sigue la [checklist para tu portátil](docs/pruebas-manuales.md) antes de considerar verificada una función física.
