# WARP3 Charger para Home Assistant

*[Deutsch](README.md) · [English](README.en.md) · [Français](README.fr.md) · [Español](README.es.md)*

> **Nota:** este texto es una traducción generada por IA de la
> documentación alemana. En caso de duda, prevalece la
> [versión alemana](README.md).

Integración no oficial de Home Assistant para el cargador **Tinkerforge
WARP3 Charger**. Lee el estado del cargador mediante MQTT y puede
controlarlo: modo de carga, corriente de carga, límites de carga, plan de
carga Eco, inicio y parada.

Los nombres de las entidades siguen el idioma de Home Assistant (inglés,
alemán, francés, español). Los textos de estado y las opciones de selección
están en alemán (por ejemplo «Schnell» = rápido, «Täglich» = diario).

## ⚠️ Uso bajo tu propia responsabilidad

Es un proyecto personal. No tiene relación con Tinkerforge GmbH, que no lo
respalda ni lo revisa.

* **Sin garantía ni responsabilidad.** El software se proporciona sin
  ninguna garantía. El autor no se hace responsable de daños al vehículo,
  al cargador o a la instalación eléctrica, de costes, valores erróneos ni
  de sus consecuencias.
* **La integración controla cargas de hasta 22 kW.** No es un dispositivo
  de protección. Los fusibles, la protección de cables y la gestión de
  carga deben estar bien dimensionados con independencia de Home Assistant.
* **Cambia ajustes del cargador de forma permanente.** Varios interruptores
  y reguladores escriben en la configuración del cargador (memoria flash),
  por ejemplo «Globales Strom-Limit» (límite de corriente global), «Power
  Manager aktiv» o «Benutzerfreigabe» (habilitación de usuario). Una
  automatización que cambie esos valores continuamente desgasta la memoria.
* **Las habilitaciones pueden permitir o bloquear la carga a cualquiera.**
  «Benutzerfreigabe», «Lastmanagement-Freigabe» y «Externe Freigabe» actúan
  sobre la habilitación de carga del cargador. Si no sabes qué hacen,
  déjalas sin cambiar.
* **Apenas probado.** La integración está pensada para todas las variantes
  WARP3 (Smart y Pro, 11 kW y 22 kW), pero solo se ha usado con un WARP3
  Charger Smart 22 kW sin contador. El soporte para cargadores con contador
  y modelos de 11 kW sigue la documentación y solo se ha probado con datos
  simulados.
* **Credenciales.** El usuario y la contraseña del broker MQTT se guardan
  sin cifrar en la configuración de Home Assistant.

Si no estás de acuerdo, no instales la integración.

### Sin soporte

No existe derecho a ayuda, corrección de errores ni desarrollo adicional.
Leo las incidencias y preguntas en GitHub solo de forma ocasional y no las
respondo de manera fiable. Si necesitas algo, puedes adaptar el código
según la licencia.

## Requisitos

* Home Assistant 2025.3 o posterior; el icono de la integración se muestra
  a partir de 2026.3
* Un broker MQTT en la red (por ejemplo el complemento «Mosquitto broker»)
* Un WARP3 Charger con la interfaz MQTT activada

La integración incluye su propio cliente MQTT. La integración MQTT de Home
Assistant no es necesaria ni se usa.

### Configurar el cargador

En la interfaz web del cargador, en **Interfaces → MQTT**:

1. Activa MQTT e introduce la dirección, el puerto y las credenciales del
   broker.
2. El **prefijo de topic** debe tener la forma `<prefijo>/<UID>`. El valor
   predeterminado del cargador es `warp3/<UID>`, por ejemplo `warp3/X1y`.
   El UID aparece en la interfaz web del cargador y en la placa de
   características.
3. Para que Home Assistant pueda controlar el cargador, «solo lectura» no
   debe estar activo.
4. Guarda y reinicia el cargador.

## Instalación

Al instalar confirmas haber leído el apartado «Uso bajo tu propia
responsabilidad».

1. En HACS, busca «WARP3 Charger» y descárgalo.

   Si HACS no lo encuentra: añade este repositorio como repositorio
   personalizado de tipo «Integración» y descárgalo. Sin HACS: copia la carpeta
   `custom_components/warp3_charger` a
   `<config>/custom_components/warp3_charger`. `<config>` es la carpeta que
   contiene `configuration.yaml`.
2. Reinicia Home Assistant.
3. Ajustes → Dispositivos y servicios → Añadir integración →
   «WARP3 Charger».

| Campo | Significado |
|---|---|
| Name | Nombre del dispositivo en Home Assistant. De él se derivan los ID de entidad; con el valor predeterminado «WARP3 Charger», los paneles de ejemplo funcionan sin cambios. |
| UID | UID del cargador, la segunda parte del prefijo de topic |
| MQTT Topic Prefix | primera parte del prefijo de topic, por defecto `warp3` |
| MQTT Broker Host/IP, Port | dirección del broker |
| Usuario y contraseña MQTT | solo si el broker exige inicio de sesión |

Si tras 30 segundos no aparecen valores, el registro de Home Assistant
contiene una indicación con el topic esperado.

**Cambiar el broker más adelante:** Ajustes → Dispositivos y servicios →
WARP3 Charger → ⋮ → **Reconfigurar**. Si el campo de la contraseña queda
vacío, se mantiene la contraseña guardada.

## Funciones

| Tipo | Entidades |
|---|---|
| Selección | modo de carga, modo de carga predeterminado, duración de carga predeterminada y actual, salida del plan de carga Eco |
| Interruptor | habilitación externa, inicio automático, habilitación de gestión de carga, habilitación de usuario, carga con excedente FV, modo Eco, carga trifásica, plan de carga Eco, límite de tiempo de carga |
| Número | límite de corriente externo y global, potencia objetivo de red, potencia Eco garantizada, límites de energía, duraciones de carga, duración del plan de carga Eco |
| Botón | iniciar carga, detener carga, quitar limitación externa, desactivar plan de carga y límite de energía |
| Hora | hora de salida del plan de carga Eco |
| Sensor | estado (IEC, controlador de carga, contactor, error), modo de carga, potencia y energía además de potencia, corriente y tensión por fase (solo con contador), límites de corriente, fases, potencia en el punto de conexión, excedente FV, límites de carga, sesiones de carga, valores de diagnóstico |

Mientras el broker MQTT no esté accesible, todas las entidades están «no
disponibles».

### Modos de carga

Los modos de carga que ofrece un cargador dependen de sus ajustes (carga
con excedente FV, Eco). La selección en Home Assistant muestra exactamente
los modos que comunica el cargador:

| activo en el cargador | modos ofrecidos |
|---|---|
| ni excedente FV ni Eco | Aus (apagado), Schnell (rápido) |
| excedente FV | Aus, PV, Min+PV, Schnell |
| Eco | Aus, Eco, Eco+Min, Schnell |
| excedente FV y Eco | Aus, PV, Eco+PV, Schnell |

### Indicaciones de uso

* **Detener carga** solo funciona mientras hay un vehículo conectado. Como
  interruptor general permanente, usa el modo «Aus» (apagado).
* **Límites de corriente:** 0 A bloquea la carga; en otro caso se necesitan
  al menos 6 A; los valores intermedios se elevan a 6 A. El máximo de los
  reguladores es la corriente configurada en el cargador (16 A con 11 kW,
  hasta 32 A con 22 kW). El límite global se guarda en el cargador, el
  externo no. El límite externo está pensado para automatizaciones; solo
  actúa si «Externe Freigabe» (habilitación externa) está activada.
* **Ajustes del cargador:** «PV-Überschuss-Laden aktiv», «Eco-Modus aktiv»,
  «Ziel Netzbezug», «Garantierte Eco-Leistung» y «Standard-Lademodus»
  escriben en la configuración del cargador. La documentación no indica si
  el cargador los aplica de inmediato o tras un reinicio; en caso de duda,
  reinicia el cargador.
* **Carga trifásica** («3-phasig laden») solo actúa si la conmutación de
  fases del cargador está en «control externo».
* **Plan de carga Eco activo** solo activa o desactiva el plan de carga.
  Actúa en un modo de carga Eco. Elige el modo en „Lademodus".
* **Solo se escribe lo que cambias.** Si el cargador aún no ha enviado un
  ajuste (p. ej. el plan de carga Eco), Home Assistant muestra un error en
  lugar de escribir valores predeterminados.
* **Potencia y energía** solo las proporciona un cargador con contador
  (WARP3 Pro o instalado después). Entonces aparecen también sensores de
  potencia, corriente y tensión por fase. En el WARP3 Smart, potencia y
  energía quedan «desconocidas» y los sensores por fase no se crean.
* **Contactor, fallo DC, entrada de apagado, desconexión CP** leen las
  señales del controlador de carga según la asignación de pines de WARP3 y
  WARP4. En hardware más antiguo quedan «desconocidos».
* **Las órdenes que no se pueden enviar** (sin conexión al broker, ajustes
  del cargador aún no recibidos) muestran un error en Home Assistant.

## Paneles

La carpeta [`dashboards`](dashboards) contiene dos ejemplos de Lovelace:

* `warp3_dashboard.yaml`: panel propio con una vista completa
* `warp3_ansicht.yaml`: una sola vista para añadir a un panel existente

Ambos usan los ID de entidad creados con el nombre de dispositivo «WARP3
Charger» (`sensor.warp3_charger_…`), en concreto los alemanes. Con otro
nombre, adapta el prefijo con buscar y reemplazar. Si Home Assistant estaba
configurado en otro idioma al instalar, las entidades nuevas se llaman en ese
idioma. Adapta entonces los ID en el panel.

## Solución de problemas

| Síntoma | Causa / solución |
|---|---|
| La configuración indica «Could not connect to MQTT broker» | Dirección, puerto o credenciales del broker incorrectos |
| La integración carga, pero todos los valores quedan «desconocidos» | El prefijo de topic o el UID no coinciden con el cargador; MQTT no activado en el cargador |
| Conmutar no tiene efecto | MQTT del cargador está en «solo lectura»; o el ajuste requiere reiniciar el cargador |
| «No connection to the MQTT broker» al enviar una orden | El broker no está accesible; la orden no se envió |
| «The wallbox has not sent its settings … yet» | Poco después de iniciar Home Assistant; espera un momento y vuelve a intentarlo |
| No se puede elegir un modo de carga | El cargador no lo ofrece (excedente FV o Eco no activos) |
| Todas las entidades «no disponibles» | El broker MQTT no está accesible |

Registro detallado en `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.warp3_charger: debug
```

## Limitaciones conocidas

* Los nombres de las entidades siguen el idioma de Home Assistant. Los
  textos de estado y las opciones de selección están en alemán.
* La integración no detecta si el propio cargador sigue conectado al
  broker. Si el cargador falla, se mantienen los últimos valores.
* Dos contadores que cambian cada segundo («Laufzeit» tiempo de
  funcionamiento, «Zeit seit Statuswechsel» tiempo desde el cambio de
  estado) están desactivados por defecto.
* Algunas funciones usan topics que no se describen en la documentación de
  la API de Tinkerforge y que pueden cambiar con un firmware nuevo: el plan
  de carga Eco (`eco/charge_plan`), la lista de modos de carga ofrecidos
  (`charge_manager/supported_charge_modes`) y la potencia en el punto de
  conexión y el excedente FV (`power_manager/low_level_state`).
* Las pruebas se ejecutan contra un broker simulado con datos de un WARP3
  Charger Smart (firmware 2.9).

## Pruebas

```sh
pip install pytest-homeassistant-custom-component "paho-mqtt>=2.0.0"
pytest
```

Las pruebas inician una instancia de prueba de Home Assistant y sustituyen
el cliente MQTT por una imitación. No sustituyen una prueba con hardware
real.

## Origen y licencia

Implementación propia basada en la documentación pública de la API del
WARP Charger (<https://docs.warp-charger.com>), contrastada con su estado
del 8 de noviembre de 2026.

Licencia: MIT, ver [LICENSE](LICENSE). WARP y Tinkerforge son marcas de
Tinkerforge GmbH.
