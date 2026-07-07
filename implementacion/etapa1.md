# Plan Detallado - Etapa 1: Estructuración POO, Sensores en Paralelo y Simulación Wokwi

Este documento detalla a nivel conceptual la arquitectura y las tareas de la **Etapa 1** del firmware ESP32 (`ElectroLinkIoT`). Incluye el diseño modular orientado a objetos, la instrumentación dual de sensores, la lógica de protección preventiva local y la configuración completa del simulador Wokwi.

---

## 1. Estructura Final de Archivos del Firmware

```text
ElectroLinkIoT/
│
├── ElectroLinkIoT.ino          # Punto de entrada. Loop polimórfico con lectura dual y corte preventivo
├── Config.h                    # Constantes globales, OFFLINE_DEMO_MODE y variables extern de umbrales
├── Pins.h                      # Asignación física de GPIOs (sin cambios respecto al original)
│
├── Sensor.h                    # [NUEVO] Interfaz abstracta base para todos los sensores
├── Acs712Sensor.h              # [MODIFICADO] Hereda de Sensor. Lectura analógica por efecto Hall
├── Ina219Sensor.h              # [NUEVO] Hereda de Sensor. Lectura digital I2C de alta precisión
│
├── Actuator.h                  # [NUEVO] Interfaz abstracta base para todos los actuadores
├── RelayActuator.h             # [MODIFICADO] Hereda de Actuator. Control del relé de corte
├── BuzzerActuator.h            # [MODIFICADO] Hereda de Actuator. Control del zumbador acústico
│
├── LedIndicators.h             # Control de terna de LEDs (verde/amarillo/rojo). Sin cambios
├── OledDisplay.h               # Pantalla OLED I2C 128x64. Sin cambios
├── AlertService.h              # [MODIFICADO] Evaluación de alertas con umbrales dinámicos
│
├── WiFiConnectivityDriver.h    # [NUEVO] Gestión de conexión WiFi con auto-reconexión
├── HttpEdgeGatewayClient.h     # [NUEVO] Cliente HTTP con payload dual y parseo de umbrales
│
├── diagram.json                # [NUEVO] Circuito completo Wokwi con INA219 en bus I2C
└── libraries.txt               # [NUEVO] Dependencias de librerías para Wokwi
```

---

## 2. Arquitectura de Clases (POO C++)

El firmware se diseñó bajo principios de cohesión y abstracción. Cada periférico y servicio tiene su propia clase con responsabilidad única.

### A. Jerarquía de Sensores

* **`Sensor` (Clase Base Abstracta):** Define la interfaz común con métodos virtuales puros `begin()`, `readCurrent()` y `getName()`. Toda clase de sensor debe heredarla.
* **`Acs712Sensor` (Clase Hija):** Lee corriente de forma analógica a través del ADC del ESP32. Incorpora auto-calibración del punto de cero en vacío para eliminar el offset de voltaje. Actúa como sensor de respaldo ante fallas del bus I2C.
* **`Ina219Sensor` (Clase Hija):** Lee corriente, voltaje de bus y potencia a través del protocolo I2C en la dirección `0x40`. Es el sensor **primario de seguridad** por su mayor precisión y capacidad de reportar voltaje real. Si no se detecta al iniciar, el sistema continúa usando solo el ACS712.

### B. Jerarquía de Actuadores

* **`Actuator` (Clase Base Abstracta):** Define la interfaz con métodos virtuales puros `begin()`, `turnOn()`, `turnOff()` e `isOn()`. Permite tratar cualquier actuador de forma polimórfica.
* **`RelayActuator` (Clase Hija):** Controla el relé de corte eléctrico. Soporta lógica activa alta o baja mediante la constante `RELAY_ACTIVE_HIGH`. Mantiene retrocompatibilidad con los métodos `on()`, `off()` y `set()`.
* **`BuzzerActuator` (Clase Hija):** Activa o silencia el zumbador acústico. Se dispara cuando el sistema entra en estado `PELIGRO`.

### C. Controladores de Conectividad e Infraestructura

* **`WiFiConnectivityDriver`:** Encapsula toda la lógica de conexión y reconexión WiFi. El archivo principal `.ino` nunca toca la librería `WiFi.h` directamente. Implementa reintento automático cada 30 segundos si se pierde la conexión.
* **`HttpEdgeGatewayClient`:** Reemplaza al antiguo `EdgeApiClient`. Serializa un payload JSON con las lecturas de **ambos sensores** simultáneamente y parsea la respuesta del Edge para actualizar en caliente las variables globales de umbrales (`currentNormalLimit` y `currentAlertLimit`).
* **`AlertService`:** Clase utilitaria que compara la corriente máxima medida contra los umbrales dinámicos globales. Retorna el estado `NORMAL`, `ALERTA` o `PELIGRO`.
* **`LedIndicators`:** Maneja la terna de LEDs de estado de forma atómica (solo un LED activo a la vez).
* **`OledDisplay`:** Renderiza las métricas de corriente, potencia y estado del relé en la pantalla OLED I2C.

---

## 3. Propósito y Rol de Cada Sensor

| Característica | ACS712 (Analógico) | INA219 (Digital I2C) |
|---|---|---|
| Principio de medición | Efecto Hall en señal analógica | Resistencia shunt + comunicación I2C |
| Precisión | Media (ruidosa a frecuencias bajas) | Alta (resolución 12-bit) |
| Lectura de voltaje | No | Sí (voltaje de bus) |
| Lectura de potencia | Calculada externamente | Integrada en el chip |
| Rol en el sistema | Sensor de **respaldo** analógico | Sensor **primario** de seguridad |
| Falla tolerante | Usado si INA219 no se inicializa | Si falla, retorna 0.0 (sistema continúa) |

**Lógica de fusión:** El firmware toma el **valor máximo** entre ambas lecturas de corriente para evaluar el estado de alerta. Esto garantiza la mayor seguridad: si alguno de los dos detecta sobrecorriente, el sistema reacciona.

---

## 4. Mecanismo de Protección Preventiva Local

> [!IMPORTANT]
> El corte del relé en estado `PELIGRO` es **local e inmediato**. No espera confirmación del servidor Edge ni de ningún servicio externo. Funciona incluso sin conexión a internet.

Flujo de decisión en cada iteración del `loop()`:
1. Se leen `corrienteAcs` y `corrienteIna` en paralelo.
2. Se calcula `corrienteMaxima = max(corrienteAcs, corrienteIna)`.
3. `AlertService::evaluate(corrienteMaxima)` retorna el estado.
4. Si el estado es `PELIGRO` → `relay.turnOff()` + `buzzer.turnOn()` + `leds.danger()` en el mismo ciclo de CPU.
5. El log se imprime por Serial y, si hay red, se reporta al Edge en el siguiente intervalo.

---

## 5. Modo Demostración Offline (`OFFLINE_DEMO_MODE`)

La directiva en `Config.h` permite compilar dos modos distintos:

| `OFFLINE_DEMO_MODE` | Comportamiento |
|---|---|
| `false` (por defecto) | Modo Wokwi. Conecta WiFi, sincroniza umbrales con el Edge Gateway dinámicamente. |
| `true` | Modo expo física. No intenta conectar WiFi. Usa los valores `DEFAULT_NORMAL_LIMIT` y `DEFAULT_ALERT_LIMIT` definidos en `Config.h` como umbrales fijos. |

---

## 6. Configuración del Simulador Wokwi

### A. `diagram.json` — Circuito Completo

Describe todos los componentes físicos y sus conexiones:

| Componente | Tipo en Wokwi | ID | Pines relevantes |
|---|---|---|---|
| ESP32 DevKit C V4 *(Wokwi)* / DevKit V1 *(físico)* | `board-esp32-devkit-c-v4` | `esp` | TX→SerialMonitor, RX→SerialMonitor |
| OLED SSD1306 I2C | `board-ssd1306` | `oled1` | SDA→21, SCL→22, VCC→3V3 |
| Potenciómetro ACS712 | `wokwi-potentiometer` | `pot_acs` | SIG→34 *(simula señal analógica ACS712)* |
| Potenciómetro INA219 | `wokwi-potentiometer` | `pot_ina` | SIG→35 *(simula corriente INA219, modo `WOKWI_SIMULATION`)* |
| Módulo Relé | `wokwi-relay-module` | `relay1` | IN→26 |
| Zumbador | `wokwi-buzzer` | `bz1` | +→33 |
| LED Verde (NORMAL) | `wokwi-led` | `led_green` | →14 (con resistencia 220Ω) |
| LED Amarillo (ALERTA) | `wokwi-led` | `led_yellow` | →27 (con resistencia 220Ω) |
| LED Rojo (PELIGRO) | `wokwi-led` | `led_red` | →25 (con resistencia 220Ω) |

> [!NOTE]
> El INA219 **no existe como componente nativo en Wokwi**. Se simula con un potenciómetro en el pin 35.
> Al pasar al hardware físico, cambiar `WOKWI_SIMULATION false` en `Config.h` — el sensor I2C real se usará automáticamente.

> [!NOTE]
> El INA219 y el OLED comparten el bus I2C (pines 21 y 22) sin conflicto porque usan direcciones distintas (`0x3C` vs `0x40`).

### B. `libraries.txt` — Dependencias de Wokwi

Wokwi descarga automáticamente las librerías listadas en este archivo al compilar el proyecto:

```
Adafruit INA219       ← Comunicación I2C con el sensor de corriente/voltaje
Adafruit BusIO        ← Dependencia interna requerida por Adafruit INA219
ArduinoJson           ← Serialización y parseo de JSON para la Edge API
Adafruit SSD1306      ← Driver de la pantalla OLED
Adafruit GFX Library  ← Dependencia gráfica de SSD1306
```

---

## 7. Plan de Pruebas y Validación

### A. Pruebas del Dispositivo en Wokwi (Firmware Aislado)

1. **Verificar inicialización:** En la consola Serial, confirmar que ambos sensores impriman sus mensajes de inicio (`[ACS712] Zero voltage calibrado` e `[INA219] Sensor inicializado`).
2. **Simular corriente normal:** Potenciómetro al mínimo → verificar LED verde encendido, buzzer apagado, relé ON.
3. **Simular alerta media:** Mover el potenciómetro hasta superar `DEFAULT_NORMAL_LIMIT` → verificar que LED amarillo se encienda y buzzer permanezca apagado.
4. **Simular peligro:** Llevar el potenciómetro al máximo, superando `DEFAULT_ALERT_LIMIT` → verificar corte **inmediato** del relé, encendido de buzzer y LED rojo, todo en el mismo ciclo sin esperar red.
5. **Probar Modo Demo:** Cambiar `OFFLINE_DEMO_MODE` a `true` en `Config.h`, recompilar → verificar que el dispositivo **no** intente conectar WiFi y opere con los umbrales estáticos.

### B. Prueba de Integración del Sistema Completo (con Edge API)

1. Configurar `OFFLINE_DEMO_MODE false` y actualizar `EDGE_API_URL` en `Config.h` con la URL de ngrok.
2. Lanzar la Edge API localmente y ejecutar `ngrok http 3000`.
3. Correr la simulación → verificar en los logs del Edge que los payloads contienen tanto `currentAcs` como `currentIna`.
4. Si el Edge tiene umbrales configurados desde el backend, verificar que en la respuesta llegue el objeto `"thresholds"` y que el Serial del ESP32 imprima `[Edge] Umbrales actualizados`.
5. Modificar umbrales desde la app móvil → esperar la sincronización del Edge → verificar que el ESP32 recibe y aplica los nuevos límites en la siguiente lectura periódica.

---

## 8. Checklist de Tareas — Etapa 1

- [x] Crear `Sensor.h` (interfaz abstracta base de sensores)
- [x] Crear `Actuator.h` (interfaz abstracta base de actuadores)
- [x] Refactorizar `Acs712Sensor.h` para heredar de `Sensor`
- [x] Crear `Ina219Sensor.h` (sensor digital I2C nuevo)
- [x] Refactorizar `RelayActuator.h` para heredar de `Actuator`
- [x] Refactorizar `BuzzerActuator.h` para heredar de `Actuator`
- [x] Crear `WiFiConnectivityDriver.h` (gestión WiFi desacoplada)
- [x] Crear `HttpEdgeGatewayClient.h` (payload dual + parseo de umbrales)
- [x] Actualizar `Config.h` con `OFFLINE_DEMO_MODE` y variables `extern`
- [x] Actualizar `AlertService.h` para usar umbrales dinámicos globales
- [x] Reescribir `ElectroLinkIoT.ino` con arquitectura polimórfica y corte preventivo
- [x] Crear `libraries.txt` con todas las dependencias de Wokwi
- [x] Crear `diagram.json` con el circuito completo (ESP32 + OLED + INA219 + ACS + Relé + Buzzer + LEDs)
- [ ] Verificar compilación exitosa en Wokwi sin errores
- [ ] Ejecutar pruebas de simulación de alertas (pasos 1–5 de la sección 7A)
- [ ] Ejecutar prueba de integración con Edge API y ngrok (sección 7B)
