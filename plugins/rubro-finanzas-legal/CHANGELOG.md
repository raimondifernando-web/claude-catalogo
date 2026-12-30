# rubro-finanzas-legal

## 0.6.1 — 2026-12-30
- `finanzas-personales-argentina`: para la caja de la empresa ahora te manda a `charlie-cfo`, que ya viene en este paquete.

## 0.6.0 — 2026-12-29
**La skill societaria (`legal-ma-argentina`) pasa a un paquete propio, `rubro-societario`.** En Mac se instala sola con la puesta al día automática; puede tardar un día y una sesión nueva.
- **Por qué:** así se puede prender o apagar sin tocar el resto del pack.
- **Si tu computadora no se pone al día sola** (Windows, o la puesta al día apagada), el paquete nuevo no se instala solo: pedile a Claude que instale `rubro-societario`.
- **Si tenías apagado `rubro-finanzas-legal`,** el nuevo tampoco se prende.
- **Los tres agentes que la nombran** (legal comercial, impuestos y revisión de contratos) la usan si el paquete está prendido; si no, derivan a un abogado.

## 0.5.3 — 2026-12-23
- Correcciones de `legal-ma-argentina`: el detalle está en el CHANGELOG de `rubro-societario`.

## 0.5.2 — 2026-12-23
- **Compraventa de empresas:** las multas de las leyes 24.013 y 25.323 figuraban como vigentes; la Ley 27.742 (arts. 99 y 100) las derogó en 2024. Se aclara también que los plazos de vigencia no están verificados, y AFIP pasa a ARCA.
- Los agentes nombran las skills de Excel que existen.

## 0.5.1 — 2026-12-15
**Qué hace falta en Windows, escrito.** `requisitos.md` dice cómo instalar cada cosa ahí y qué falta probar. Nada que hacer en Mac.

## 0.5.0 — 2026-11-25
**7 skills nuevas de análisis de mercado, educativas y de solo lectura** (MIT, versión fijada de `himself65/finance-skills`, leídas enteras antes de entrar). Se aplican solas con la actualización; las llamás pidiendo algo del tema.
- `earnings-preview` (qué espera el mercado antes de un balance) y `earnings-recap` (cómo salió el resultado y qué cambió), `estimate-analysis` (estimaciones de analistas y sus revisiones), `stock-liquidity` (qué tan fácil es entrar y salir de una acción), `stock-correlation` (qué acciones se mueven juntas), `sepa-strategy` (método Minervini: te dice si una acción «cumple o no los criterios») y `options-payoff` (cómo paga una estrategia de opciones, con gráfico).
- **Reglas duras, escritas en cada skill (`NOTA-LOCAL.md`):** nada ejecuta ni arma órdenes, no se mueve plata, no se da consejo de inversión personalizado y no se piden claves; cierran con «análisis educativo, no asesoramiento de inversión». Los datos vienen de Yahoo y pueden tener errores: contrastar antes de decidir.
- **Python:** yfinance 1.8.0 necesita Python 3.10 o más y el de Apple es 3.9, así que cada skill trae la instrucción de correr su código con `uv` (que el actualizador instala solo). Si el plugin `yfinance` está conectado, las skills pueden usar sus herramientas sin Python.
- El plugin `yfinance` (nuevo en este catálogo) llega junto con esta actualización: el actualizador instala solo todos los paquetes del catálogo. Sus herramientas dan los datos sin Python.

## 0.4.1 — 2026-11-09
- Sincronizadas skills desde ~/.claude/skills.


## 0.4.0 — 2026-10-30
**3 agentes nuevos:** `oficial-de-cumplimiento-y-datos-ar` (bases de clientes y privacidad, Ley 25.326), `revisor-de-contratos` (semáforo de riesgos, solo lectura) y `redactor-de-sop` (procedimientos de una página). Orientativos: no reemplazan a un abogado. Se aplican solos con la actualización.

## 0.3.0 — 2026-10-29
**14 agentes nuevos de administración y operaciones para pymes argentinas:** `analista-fpa-y-tesoreria`, `asesor-legal-comercial-ar`, `cobranzas-y-pagos`, `conciliador`, `controller-de-cierre`, `pm-administracion-pyme`, `jefe-de-operaciones`, `jefe-de-logistica-ar`, `gestor-de-compras-y-proveedores`, `gestor-de-reclamos-y-devoluciones`, `planificador-de-inventario`, `onboarding-y-clima`, `reclutador`, `rrhh-generalista-ar`. Orientativos: no reemplazan a un contador ni a un abogado. Se aplican solos con la actualización.

## 0.2.0 — 2026-10-22
**Nuevo agente `contador-impositivo-ar`:** el especialista en la parte impositiva y contable de tu empresa (IVA, Ganancias, Ingresos Brutos y Convenio Multilateral, retenciones y percepciones, facturación electrónica, asientos y cierres). Prepara, ordena y revisa; no firma ni presenta: llega al contador matriculado con el problema claro, la norma citada y la pregunta precisa. Ninguna cifra de memoria: cada alícuota o vencimiento va con fuente oficial y fecha, o dice «no verificado». Se aplica solo con la actualización; lo llamás pidiendo algo de impuestos o de cierre contable.

## 0.1.1 — 2026-10-03
- requisitos.md real (qué necesita cada skill y qué pasa si falta).

## 0.1.0 — 2026-10-03
- Incorporación inicial de skills.
