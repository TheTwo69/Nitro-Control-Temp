# Pruebas de aceptación en el AN515-58

La lectura remitida por el propietario confirma DMI, BIOS V2.21, GPU, el perfil balanced y dos tacómetros. La aceptación de una función requiere comprobar el resultado visual o físico correspondiente. Conserva la versión de kernel y el estado de alimentación junto a los resultados.

| Prueba | Procedimiento | Criterio |
| --- | --- | --- |
| Inicio seguro | Abrir `nitro-native --dry-run` y leer `nitrosensectl status`. | Modelo correcto, GUI sin root, servicio conectado o estado de solo lectura explícito. Ningún diálogo de polkit para leer. |
| CPU, RAM y GPU | Comparar varias muestras con `free -b`, `sensors` si está instalado y `nvidia-smi` cuando la GPU ya esté activa. | Unidades correctas, valores razonablemente cercanos teniendo en cuenta el instante de muestreo. Una GPU suspendida presenta datos ausentes. |
| Tacómetros | Comparar `fan1_input` y `fan2_input` en el hwmon cuyo `name` sea acer. | Ambas lecturas concuerdan aproximadamente. Deben conservar sus números de canal si cambia el índice hwmon después de reiniciar. |
| PWM con ENXIO | Examinar la pestaña Controles y el JSON. | Ver el motivo de indisponibilidad. Un cero en pwm nunca se presenta como 0 RPM. |
| Gráficas | Esperar varios intervalos, recorrer las cinco métricas, alternar °F y limpiar historial. | Escalas y unidades legibles, huecos para muestras ausentes. La RAM se expresa en GiB. |
| Perfil térmico | Leer el perfil actual y previsualizar Silencioso. Solo si decides verificar una escritura, autorizar el cambio en la GUI normal. | Se solicita polkit. El perfil vuelve a leerse y coincide con sysfs. Previsualizar y autorizar Restaurar y contrastar el valor inicial. |
| Alimentación | En un estado normal con carga disponible, usar la automatización en modo de simulación y conectar/desconectar el cargador. | El registro muestra la regla seleccionada. Rendimiento/Turbo requiere corriente y carga suficiente cuando supone subir de modo. |
| GPU y catálogo | Importar el ZIP propio. Ver `catalog.gpu_match` en status. | La RTX 3050 Mobile con subsistema 1025:159c coincide, y los valores aparecen como información del INI. |
| Teclado | Ejecutar `nitrosensectl keyboard diagnose` sobre el portátil real. Previsualizar `nitrosensectl keyboard on --dry-run`. Comprobar visualmente el encendido y la restauración si se autoriza aplicar. | Si no hay proveedor legible, la GUI no ofrece aplicar RGB. Si aparece uno y se autoriza una prueba, verificar brillo, cuatro zonas y retorno visual a los colores anteriores. |
| Batería, USB, panel y arranque | Evaluar solo los controles que aparezcan en la unidad. Leer y guardar el estado antes de cada prueba opcional. | Comparar valor devuelto y efecto observable. Para funciones de arranque/USB apagado, revisar durante el siguiente arranque o apagado normal elegido por el usuario. |
| Rechazo polkit | Cancelar una solicitud de cambio real antes de concederla. | Error visible y conservación del estado previo. |
| Reinicio, bandeja y KDE Wayland | Minimizar o cerrar al área de bandeja de KDE, reabrir, salir desde el menú y repetir tras iniciar sesión. | Una sola ventana por proceso, bandeja accesible si el escritorio la ofrece. Sin cambios de firmware al abrir la GUI. |
| Juego | Probar inicialmente con la simulación del envoltorio y un ejecutable inocuo. | Respeta argumentos, espera al hijo y, en una prueba autorizada, restaura el perfil si sigue vigente. |

Si un control informa fallo, conserva su lectura y el registro de la unidad. No hace falta forzar PWM, cargar módulos ni escribir en el EC para completar las pruebas de lectura.

Para comprobar el selector, elige un color fácilmente distinguible del inicial, por ejemplo azul, en Controles. Comprueba que la vista previa conserva el estado, que Aplicar cambia las teclas, que `acer_wmi` vuelve a estar activo y que el siguiente inicio de KDE usa ese mismo color.
