# NitroSense 3.01.3056 y el Acer Nitro AN515-58

El propietario ejecutó las lecturas en CachyOS, kernel 7.3.6-3-cachyos, KDE sobre Wayland y BIOS V2.21. La captura muestra i915 para la Intel 8086:46a3 y nvidia para la RTX 3050 Mobile 10de:25a2, ambas con subsistema 1025:159c. La identidad PCI de la RTX coincide con un perfil del paquete. acer-wmi anunció cinco perfiles y devolvió balanced. El dispositivo hwmon acer devolvió 2027 y 2097 RPM. Las dos lecturas de modo devolvieron ENXIO mientras los ventiladores giraban. El teclado está apagado y la clase LED mostrada no enumera retroiluminación. El diagnóstico procede de capturas reales. Los ensayos de la aplicación se ejecutaron aparte sobre un equipo simulado.

## Qué contiene el instalador

El ZIP de 29 163 548 bytes tiene el SHA-256 `f9185452fd6baf23ac33f417a35f98686e202e10f1bd1745908e5bfcab971622`. Se extrajeron sus 108 entradas, el bundle con sus cinco APPX internos y los 21 archivos de la tabla `File` del MSI. Los cinco APPX son la aplicación x64 y cuatro paquetes de escala gráfica. El ZIP exterior también incluye diez APPX de dependencias de Microsoft. `Plugs` contiene 28 carpetas y 60 INI.

El manifiesto del APPX x64 identifica `AcerIncorporated.NitroSenseV31`, versión `3.1.3056.0`, e inicia `Win32\NitroSense.exe` como `Windows.FullTrustApplication`. Incluye un contenedor .NET Native, `resources.pri` e imágenes. El ejecutable principal conserva IL y metadatos de .NET para WPF. `NitroSense.g.resources` contiene 270 entradas, entre ellas 58 recursos XAML compilados como BAML, incluidos 27 diccionarios de idioma. Se examinaron el índice, pantallas, diccionarios inglés y español, cadenas ASCII/UTF-16, tipos y métodos. Esto permite distinguir las etiquetas globales de los controles que ofrece una pantalla concreta.

El MSI incluye `PSSvc.exe`, `PSAgent.exe`, `PSAdminAgent.exe`, `PSLauncher.exe`, `PSCreateDefaultProfile.exe`, `TsDotNetLib.dll`, el SDK Intel y componentes de audio Waves/DTS. `ServiceInstall` registra el servicio `PSSvc`, nombre visible `Predator Service`, como proceso propio con inicio bajo demanda. El CAB `media1.cab` y la tabla `File` contienen 21 archivos y ningún `.sys` o `.inf` independiente. El instalador también lleva una DLL de acciones personalizadas. Esto deja abiertos los controladores que Windows o el fabricante hayan instalado por separado.

## Qué declara el perfil del AN515-58

| Archivo | Datos relevantes |
| --- | --- |
| `Feature.ini` | `[MachineType] Type=2`, año 2022, `LauchTask/DelayTime=7` y enlace de Planet9 activado. |
| `HW_Support.ini` | `LightingType/Type:1`, `PerKey=0`, cuatro zonas rojas por defecto (`#FF0000`). Los tres grupos de atajos llevan `#009BF0`, `#00FF00` y `#FF0000`. Ajuste RGB de zonas 1/1/1 y de grupos 0,9/1/1. |
| `HW_Support.ini` | `FanSupport` habilita CPU y GPU, deshabilita System. Las opciones avanzadas son `Animation`, `LCD` y `Temperature`. Las de teclado son `Backlight`, `Sticky_Key` y `Windowskey1`. |
| `NitroSense.ini` | `OC_CPU/Count=0`. `PL_CPU/BIOSVersion=000` es el único dato de esa sección. `OC_GPU/Count=11` lleva los identificadores y los valores para núcleo y memoria. |

El lector de configuración debe aceptar `:` y `=` y conservar grafías del paquete como `LauchTask` y `FanDtail`. El directorio de modelo se selecciona por fabricante y DMI completos. Los INI aportan candidatos a comprobar. El propio método de Acer `WMIFuncCheck.DoSupportRGBKeyboard` examina `MSSMBios_RawSMBiosTables`, reconoce registros OEM de tipo 171 y construye `RGBKB=0` o `RGBKB=1`. Por eso el teclado apagado y la existencia de cuatro colores en el archivo pueden coexistir.

| Proveedor y subsistema PCI de Linux | Identificadores de dispositivo NVIDIA admitidos por este INI | Datos de perfil |
| --- | --- | --- |
| `10de`, subsistema `1025:159c` | `1f9d`, `25a2`, `25a0`, `2520`, `249d`, `24a0`, `25ad`, `28a1`, `28a0`, `25a5` | Quiet y Default, 0/0. Performance, 100/200 para núcleo/memoria. |
| `10de`, subsistema `1025:1646` | `2560` | Mismos valores. |

Los números son los literales del INI. Los mensajes del servicio expresan los ajustes internos de NVAPI en kHz. La identificación PCI de esta unidad coincide. Para habilitar OC faltaría comprobar las unidades y el dominio del reloj de memoria del controlador Linux, los límites que devuelve para esa GPU y la posibilidad de volver al valor anterior. La UI 2022 presenta tres botones con las etiquetas Quiet, Default y Performance. Sus recursos también advierten que el cambio de modo requiere corriente y al menos un 40 % de batería y que Quiet deshabilita el control de ventilación. Un cuarto botón Turbo necesita evidencia adicional.

## Comunicación con el hardware

El ejecutable WPF contiene `PredatorSense_service_namedpipe`. `PSSvc.exe` contiene el mismo nombre, `CreateNamedPipeW` y `ConnectNamedPipe`. En el cliente aparecen `WMIFunction` y `USBFunction`. El servicio traduce operaciones concretas a WMI o al SDK de la GPU. La aplicación y el agente administrativo también tienen rutas de consulta propias. El equivalente propuesto en Linux es un servicio D-Bus con operaciones concretas como leer sensores o elegir un perfil.

| Evidencia en Windows | Qué se recuperó |
| --- | --- |
| `ROOT\WMI`, `AcerGamingFunction` | `GetGamingSysInfo`, `GetGamingProfile`, `SetGamingProfile`, `SetGamingFanBehavior`, `SetGamingFanSpeed`, `SetGamingFanTable`, `SetGamingKBBacklight`, `SetGamingRgbKb`, `GetGamingLEDColor`, `SetGamingLEDColor`, `SetGamingLEDBehavior`, `GetGamingMiscSetting` y `SetGamingMiscSetting`. Su presencia en el servicio compartido no prueba que cada método responda en este modelo. |
| `APGeAction`, `APGeEvent` | `GetFunction` y `SetFunction` en la clase de acciones. `PSAdminAgent.exe` consulta la clase de eventos y registra cambios de alimentación y retroiluminación. |
| Parámetros WMI | `gmInput/gmOutput` para la familia gaming y `uiInput/uiOutput` para `APGeAction`. Las cadenas registran 32 bits de entrada y 64 de salida en varias consultas, y 64 de entrada y 32 de salida en varios ajustes. El teclado también presenta una ruta de entrada por elementos. |
| Datos de aplicación | `ColorRGB` contiene R, G y B. `ZoneContent` contiene estado y color. `PatternContent` incluye velocidad y dirección. `SYSTEM_POWER_STATUS` conserva estado de red, batería, porcentaje y autonomía. Son formatos de la aplicación y de Windows. |
| Otros proveedores | `ROOT\CIMV2` y `Win32_Processor`, tablas SMBIOS para opciones físicas, NVAPI para frecuencias/uso/P-states, SDK Intel y DLL de efectos de audio. |
| ACPI, EC e IOCTL | El firmware del ejemplar no acompaña al ZIP. No se recuperaron sus rutas AML, un mapa de registros EC validado ni una interfaz privada de IOCTL necesaria para el port. El paquete tampoco suministra los límites físicos de temperatura o RPM por variante. |

En `acer-wmi`, el GUID gaming es `7A4DDFE7-5B5D-40B4-8595-4408E0CC7F56` y el de eventos Acer es `676AA15E-6A47-4D9F-A2CC-1E6D18D14026`. Son identificadores contrastados en Linux. En el controlador 7.1, la consulta de información es el método 5, la pareja de comportamiento de ventilador 14/15, la de velocidad 16/17 y la de ajustes varios 22/23. Su respuesta de sensores empaqueta estado y lectura en campos distintos. El controlador convierte temperatura a milésimas de grado, conserva las RPM y adapta la escala del control de velocidad a la de hwmon. La aplicación puede consumir esa ABI sin construir paquetes de firmware. [Código de acer-wmi en Linux 7.1](https://github.com/torvalds/linux/blob/v7.1/drivers/platform/x86/acer-wmi.c) · [ABI hwmon](https://docs.kernel.org/hwmon/sysfs-interface.html)

## Funciones de Windows y equivalentes en Linux

**Soportado** significa que Linux ofrece un mecanismo conocido para esa función. **Parcial** indica que depende del equipo, el controlador, una comprobación pendiente o que la alternativa cambia el comportamiento. **Imposible** se limita al componente propietario concreto o a la capacidad excluida por el perfil. Todos los estados de la tabla son de viabilidad. El README enumera las funciones que llegaron a la versión 0.1.0.

| Función de Windows | Mecanismo original | Equivalente en Linux | Estado |
| --- | --- | --- | --- |
| Carga de CPU, RAM, gráficas e historial | La página de monitorización conserva muestras, mínimos y máximos. RAM es un requisito adicional. | Diferencias de `/proc/stat`, `MemTotal` y `MemAvailable` de `/proc/meminfo`, historial local y gráficas. | Soportado |
| Temperatura y frecuencia CPU | Información WMI y datos de CPU del sistema. | `hwmon`/`coretemp` y políticas `cpufreq`. Leer etiquetas y distinguir reloj observado del solicitado. | Parcial |
| Temperatura, uso y frecuencia GPU | Sensores Acer y NVAPI. La interfaz contempla dGPU en reposo. | NVML para NVIDIA, interfaces DRM o hwmon según la iGPU y su driver. Indicar suspensión o dato ausente. | Parcial |
| RPM de CPU y GPU | `GetGamingSysInfo`, dos grupos declarados. | `acer-wmi` y `fan*_input`. Identificar el dispositivo y el canal. | Parcial |
| Auto, Máximo y Personalizado | `SetGamingFanBehavior` y `SetGamingFanSpeed`. La UI tiene deslizadores independientes y opción Auto por canal. | `pwm*` y `pwm*_enable` si el driver los expone para esos canales. Verificar retorno a Auto. | Parcial |
| Curvas de temperatura y CoolBoost | Existe `SetGamingFanTable`. La pantalla original demuestra consignas manuales y describe CoolBoost para Auto. | Curva de usuario solo con sensores fiables, control validado y retorno a firmware. CoolBoost requiere una función específica. | Parcial |
| Tercer ventilador System | `System=0` en este modelo. | Omitir el tercer control. | Imposible según este perfil |
| Silencioso, Equilibrado, Rendimiento y Turbo | Planes de Windows y modos Acer son controles distintos. La pantalla 2022 ofrece tres modos. | En el backend Acer v4, `quiet`, `balanced`, `balanced-performance` y `performance` corresponden a Quiet, Balanced, Performance y Turbo. Filtrar por las opciones que anuncie el equipo con su alimentación actual. | Parcial |
| OC de núcleo y VRAM | NVAPI y once coincidencias PCI completas. | NVML por dominio y P-state cuando el controlador lo permita. NV-CONTROL de `nvidia-settings` depende de X y sus atributos. | Parcial |
| PL1 y PL2 | El INI carece de potencias y tiempos. | En Intel, enumerar restricciones RAPL por nombre y capacidad en `powercap`. Los límites de fábrica Acer siguen pendientes. | Parcial |
| OC de CPU | `OC_CPU/Count=0`. | Omitir perfiles de OC de CPU para esta configuración. | Imposible según este perfil |

En 6.18 el modelo usa `quirk_acer_predator_v4`. En 7.1 tiene una entrada propia con `predator_v4` y `pwm`. Una distribución puede portar el cambio a otro kernel. La existencia de RPM tampoco demuestra permiso o capacidad de control. `nvidia-smi` sirve de contraste manual para las métricas de la dGPU. [Linux 6.18](https://github.com/torvalds/linux/blob/v6.18/drivers/platform/x86/acer-wmi.c) · [Linux 7.1](https://github.com/torvalds/linux/blob/v7.1/drivers/platform/x86/acer-wmi.c) · [Perfiles de plataforma](https://docs.kernel.org/userspace-api/sysfs-platform_profile.html) · [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/index.html) · [Consultas NVML](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceQueries.html) · [Ajustes NVML](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceCommands.html) · [RAPL y powercap](https://www.kernel.org/doc/html/latest/power/powercap/powercap.html)

| Función de Windows | Mecanismo original | Equivalente en Linux | Estado |
| --- | --- | --- | --- |
| Cuatro zonas, color, brillo, efectos y apagado | Ajustes WMI de teclado, perfiles de color y sonda SMBIOS. La UI incluye respiración, onda, zoom, desplazamiento y neón, con velocidad/dirección según efecto. | Interfaz multicolor si enumera las zonas, o backend comunitario específico de cuatro zonas. Confirmar luz física, brillo y cada efecto. | Parcial |
| Iluminación por tecla | `PerKey=0`. Los recursos de selección de teclas son globales. | Ocultar el editor por tecla en este perfil. | Imposible según este perfil |
| Retroiluminación por inactividad | Opción de 30 s y operación WMI específica. | `backlight_timeout` si lo expone el controlador. Un LED genérico de brillo por sí solo no acredita temporizador ni RGB. | Parcial |
| Sticky Keys y teclas Windows/Menú | Windows consulta `SystemParametersInfo` y usa el agente para el control de teclas. | Accesibilidad y atajos del escritorio. Depende del compositor en Wayland y del alcance del bloqueo. | Parcial |
| Teclas NitroSense/Turbo y sus colores | Eventos del agente, tres grupos de colores en el INI. La existencia de una tecla Turbo física queda abierta. | Eventos de entrada del kernel y atajos de sesión. Color solo si el hardware ofrece un LED direccionable para ese grupo. | Parcial |
| Unidad °C/°F e historial | Preferencia `Degree`, conversión visual y borrado de historial. | Preferencia de usuario, conversión de unidades y almacenamiento local. | Soportado |
| LCD overdrive | Acer consulta la capacidad en SMBIOS antes de mostrar el ajuste. | Atributo de firmware o controlador específico del panel. Verificar panel y lectura del estado. | Parcial |
| Animación/sonido de arranque | `Animation` aparece como opción avanzada. El INI no define si controla el sonido ni su alcance. | Solo si el backend Nitro expone el ajuste y permite verificarlo al arrancar. | Parcial |
| Límite de carga y USB con el equipo apagado | Solicitados como funciones de firmware, sin valores en los tres INI del modelo. | `charge_control_end_threshold` o `battery_limiter` para la batería y `usb_charging` si el controlador lo ofrece. | Parcial |
| Solo dGPU, WhisperMode y GeForce Experience | Comprobaciones de MUX/DisplayPort tipo C, reinicio y rutas NVIDIA. | Control MUX únicamente con firmware compatible. PRIME resuelve la elección de GPU por aplicación. WhisperMode y el cliente Windows carecen de equivalencia exacta demostrada. | Parcial |
| Audio DTS, Waves y TrueHarmony | Modos y DLL de audio APO para Windows. | Presets PipeWire/WirePlumber o EasyEffects como alternativa audible. | Imposible reproducir exactamente el APO con este material |
| Perfiles, importación, exportación y automatización | Gestor de perfiles de iluminación y atajos, XML, agente y eventos de alimentación. | Datos de usuario, sesión de escritorio, UPower y lanzamiento explícito de juegos. Los lanzadores externos requieren integración propia. | Soportado para guardar y organizar, parcial al aplicar hardware o detectar juegos |
| Macros, asignación y lanzamiento de aplicaciones | Recursos compartidos para grabar, retardar, importar y asociar acciones. | Atajos del escritorio o lanzador local. Verificar teclas físicas y permisos de sesión antes de ofrecer macros. | Parcial |
| Logos, barra de luz, GPU2, SLI y accesorios | El catálogo compartido contiene estas rutas y recursos. Los INI del modelo no los declaran como dispositivos instalados. | Mostrar solo dispositivos enumerados y respaldados por la variante. | Parcial, sin evidencia en esta unidad |
| Planet9 y promociones | `Planet9=1` y un enlace en `Feature.ini`. | Abrir el sitio en el navegador si está disponible. La integración interna del servicio requeriría su API. | Soportado como enlace, parcial para la integración |
| Gestión de apps y actualización | Recursos de búsqueda, desinstalación y utilidades de despliegue de Windows. | Centro de software o gestor de paquetes para la aplicación Linux. | Imposible reutilizar el instalador Windows como actualizador nativo |
| Windows Hello | No se identificó como función de esta versión de NitroSense. | Autenticación del escritorio y polkit para acciones privilegiadas. | Fuera del producto original |

## Comparación con proyectos existentes

- **Linuwu-Sense** incluye una entrada específica para el AN515-58, cuatro zonas y una corrección de RGB para este modelo. En el código examinado, el grupo `nitro_sense` contiene ventilación, batería, carga USB y temporizador. LCD y sonido de arranque requieren comprobar su exposición concreta. [Código de Linuwu-Sense](https://github.com/0x7375646F/Linuwu-Sense/blob/main/src/linuwu_sense.c)
- **DAMX** usa su variante Div-Linuwu-Sense. Sus notas anuncian el AN515-58 y explican que retiraron la activación predeterminada de LCD overdrive por conflictos entre modelos. [Publicaciones de DAMX](https://github.com/PXDiv/Div-Acer-Manager-Max/releases)
- **Linux-NitroSense**, de DuckySoLucky, incluye el AN515-58 en su lista y documenta la dependencia de acceso directo al EC. **NitroSense-Linux**, de negihimanshu015, identifica el AN515-57 como equipo probado. Una lista de modelos compatibles no prueba las funciones en este portátil. [Linux-NitroSense](https://github.com/DuckySoLucky/Linux-NitroSense) · [NitroSense-Linux](https://github.com/negihimanshu015/NitroSense-Linux)
- **Predator Sense para Linux** marca RGB probado en el AN515-58, RPM/perfiles pendientes de prueba y PWM experimental en su proyecto. **acer-wmi-battery** registra un informe de funcionamiento para ese modelo. [Matriz Predator Sense](https://github.com/cleyton1986/predator-sense#compatibility) · [Modelos de acer-wmi-battery](https://github.com/frederik-h/acer-wmi-battery/blob/main/MODELS.md)
- **lm-sensors** lee interfaces hwmon registradas. **RyzenAdj**, la herramienta habitual para las APU AMD, requiere una CPU AMD compatible. **intel-undervolt** tiene requisitos propios de CPU y firmware. Para PL1/PL2 se prioriza la ABI de `powercap`. [lm-sensors](https://github.com/lm-sensors/lm-sensors) · [RyzenAdj](https://github.com/FlyGoat/RyzenAdj) · [intel-undervolt](https://github.com/kitsunyan/intel-undervolt) · [nvidia-settings](https://github.com/NVIDIA/nvidia-settings)
