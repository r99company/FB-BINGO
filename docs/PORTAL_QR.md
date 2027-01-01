# QR de consulta de cartones

En el Generador, **Opciones avanzadas → Portal QR**, introduce la URL HTTPS de
la página de consulta y pulsa **Guardar URL QR**. Deja vacío el campo si el
portal aún no está habilitado. Se imprime una reserva claramente identificada,
no un código falso. Desactiva QR para imprimir sin esta sección.

Cada QR se genera localmente con corrección de errores M, cuatro módulos de
margen blanco y un área estándar de 54 puntos (19,05 mm). El código contiene
una URL con el parámetro `carton` igual al serial completo guardado, por ejemplo
`https://mi-portal.example/?carton=0001-000001`. Cualquier parámetro previo
se conserva salvo `carton`, que se reemplaza. La URL debe mantenerse estable
para que las reimpresiones mantengan el mismo enlace. No se regenera el cartón.
Evita URL largas; el programa rechaza las que no caben con módulos legibles.

Este identificador no acredita compra, propiedad ni premio. El portal debe
validar el cartón dentro de la partida actual y controlar el acceso; no se
incluyen datos personales, pagos ni estado de venta en los QR. El portal demo
solo debe corresponder a cartones de prueba; para producción, configurar un
portal propio con API de consulta de solo lectura, alcance por salón y acceso
autorizado. No publicar una base maestra de cartones para este fin.

## Distribución de impresión

La opción inicial **Dos columnas iguales** coloca los mismos seis cartones
en ambas columnas de la hoja A4: 6 cartones únicos, 12 físicos. Se conservan
la matriz, serial y QR en la segunda columna. Por cada copia de un lote de
15.000 cartones únicos se imprimirán 2.500 hojas (30.000 físicos).
Desmarca la opción para usar hasta 12 cartones distintos por hoja: 1.250
hojas (15.000 físicos). La vista previa, exportación SVG de la primera hoja y
la impresión/PDF del rango utilizan la distribución seleccionada. Reimprimir
no modifica los cartones guardados.
