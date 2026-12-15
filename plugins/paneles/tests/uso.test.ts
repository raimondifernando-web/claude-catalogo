import { expect, mock, test } from 'claude-code/testing'
import type { On } from 'claude-code'

// El mundo de abajo: reloj fijo, panel vacío, mediciones y desglose de mentira.
function fondo(on: On, opciones: { usageFalla?: boolean; compacta?: number; tokens?: number; compactaSola?: boolean } = {}) {
  mock.clock(on, { now: Date.parse('2026-10-10T13:00:00Z') })
  on('ui.render', ($, e) => {
    const { Box } = $.ui.resolve(e)
    return h(Box, {})
  })
  on('session.measure', (_$, e) => ({ changed: e.changed }))
  on('prompt.submit', (_$, e) => ({ text: e.text }))
  on('session.usage', () => {
    if (opciones.usageFalla) throw new Error('sin medición todavía')
    return ({
      value: {
      startedAt: 0,
      rateLimits: [],
      context: {
        tokens: opciones.tokens ?? 236_597,
        window: 1_000_000,
        percent: 24,
        breakdown: {
          categories: [
            { name: 'Messages', tokens: 95_000, color: 'claude', isDeferred: false, kind: 'used' },
            { name: 'MCP tools', tokens: 32_000, color: 'permission', isDeferred: false, kind: 'used' },
            { name: 'Free space', tokens: 700_000, color: 'inactive', isDeferred: false, kind: 'free' },
          ],
          ...(opciones.compacta ? { rawMaxTokens: opciones.compacta, isAutoCompactEnabled: opciones.compactaSola ?? true } : {}),
        },
      },
      },
    }) as never
  })
}

const PANEL = {
  component: 'Pane' as const,
  requestId: 'medidor-uso',
  props: {
    title: 'Uso',
    isFocused: false,
    bodyColumns: 36,
    placement: 'dock' as const,
    scroll: { offset: 0, bodyRows: 30 },
    view: {},
  },
}

const LIMITES = [
  { kind: 'five_hour', percentUsed: 1, resetsAt: '2026-10-10T17:49:59Z' },
  { kind: 'seven_day', percentUsed: 95, resetsAt: '2026-10-10T17:59:59Z' },
]

test('muestra contexto por categoría, límites y qué gastó más', async ($, on) => {
  fondo(on)
  await $.prompt.submit({ text: '/arrancar' })
  await $.session.measure({
    context: { tokens: 236_597, window: 1_000_000, percent: 24 },
    rateLimits: LIMITES,
    cost: { usd: 3 },
    changed: ['context', 'rateLimits', 'cost'],
  })
  await $.prompt.submit({ text: 'seguimos con el panel' })
  await $.session.measure({
    context: { tokens: 240_000, window: 1_000_000, percent: 24 },
    rateLimits: LIMITES,
    cost: { usd: 4 },
    changed: ['context', 'cost'],
  })

  for (const surface of ['terminal', 'desktop'] as const) {
    const ui = await $.ui.mount({ plugin: 'paneles', surface, ...PANEL })
    expect(await ui.find({ type: 'Text', text: /95 %/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /Se renueva hoy a las 14:59/ })).toBeDefined()
    expect(await ui.find({ type: 'Text', text: /\/arrancar/ })).toBeDefined()
    await ui.unmount()
  }

  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  // El detalle de colores del contexto arranca plegado: se despliega tocando «Detalle del contexto».
  expect((await ui.findAll({ type: 'Svg' })).map(x => String(x.props.alt))).not.toContain('Mensajes 95K, MCP 32K')
  await ui.press({ key: 'leyenda' })
  const graficos = (await ui.findAll({ type: 'Svg' })).map(x => String(x.props.alt))
  expect(graficos).toContain('Mensajes 95K, MCP 32K')
  expect(await ui.find({ type: 'Text', text: /^75 %$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /modelo más barato/ })).toBeDefined()
  // Sin Codex ni Gemini: no aparece nada de eso ni ningún error técnico.
  expect(await ui.find({ type: 'Text', text: /Codex|Gemini|rror/ })).toBeUndefined()
  await ui.unmount()
})

test('sin medición todavía avisa que espera', async ($, on) => {
  fondo(on)
  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  expect(await ui.find({ type: 'Text', text: /Esperando/ })).toBeDefined()
  await ui.unmount()
})

// ---------- Arreglos de 2026-10-14 ----------
test('cada mensaje abre el panel DENTRO del hook (así cuenta como pedido de la persona y se dibuja con cualquier ancho)', async ($, on) => {
  fondo(on)
  on('session.start', (_$, e) => ({ cwd: e.cwd }) as never)
  on('command.register', () => ({ value: { command: 'uso' } }) as never)
  let aperturas = 0
  on('ui.open', (_$, e) => {
    if (e.id === 'medidor-uso') aperturas++
    return { value: { isPlaced: false } } as never
  })
  await $.session.start({ cwd: '/proy' } as never)
  const alArrancar = aperturas
  await $.prompt.submit({ text: 'hola' } as never)
  expect(aperturas).toBe(alArrancar + 1)
  await $.prompt.submit({ text: 'otro' } as never)
  expect(aperturas).toBe(alArrancar + 2)
})

test('si una lectura falla al arrancar, el arranque no se cae y el panel igual se abre', async ($, on) => {
  fondo(on, { usageFalla: true })
  on('session.start', (_$, e) => ({ cwd: e.cwd }) as never)
  on('command.register', () => ({ value: { command: 'uso' } }) as never)
  let aperturas = 0
  on('ui.open', () => {
    aperturas++
    return { value: { isPlaced: true } } as never
  })
  await $.session.start({ cwd: '/proy' } as never)
  expect(aperturas).toBeGreaterThan(0)
})

// ---------- Arreglo de 2026-12-15 ----------
// El porcentaje va hacia el punto en que la sesión se compacta sola (el chip de la app), no sobre la ventana de 1M.
// Caso real: 302k tokens con la compactación en 457,2k → 66 %, no 30 %.
const MEDICION = { context: { tokens: 302_000, window: 1_000_000, percent: 30 }, rateLimits: [], changed: ['context'] }

test('el porcentaje de contexto va sobre la ventana de compactación, como el chip de la app', async ($, on) => {
  fondo(on, { compacta: 457_200, tokens: 302_000 })
  await $.session.measure(MEDICION as never)
  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  expect(await ui.find({ type: 'Text', text: /^66 % hacia compactar · faltan 155K$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /302K de 1M · 30 % del total/ })).toBeDefined()
  await ui.unmount()
  const terminal = await $.ui.mount({ plugin: 'paneles', surface: 'terminal', ...PANEL })
  expect(await terminal.find({ type: 'Text', text: /^66 % hacia compactar$/ })).toBeDefined()
  await terminal.unmount()
})

test('sin una ventana de compactación menor, o con una igual a la del modelo, queda el porcentaje de la app', async ($, on) => {
  fondo(on, { compacta: 1_000_000, tokens: 302_000 })
  await $.session.measure(MEDICION as never)
  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  expect(await ui.find({ type: 'Text', text: /^24 % usado$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /del total|compactar/ })).toBeUndefined()
  await ui.unmount()
})

test('con la compactación automática apagada queda el porcentaje de la app', async ($, on) => {
  fondo(on, { compacta: 457_200, tokens: 302_000, compactaSola: false })
  await $.session.measure(MEDICION as never)
  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  expect(await ui.find({ type: 'Text', text: /^24 % usado$/ })).toBeDefined()
  await ui.unmount()
})

test('si después falla la lectura, no queda un número calculado con el dato viejo', async ($, on) => {
  const opciones: { usageFalla?: boolean; compacta?: number; tokens?: number } = { compacta: 457_200, tokens: 302_000 }
  fondo(on, opciones)
  await $.session.measure(MEDICION as never)
  opciones.usageFalla = true
  await $.session.measure(MEDICION as never)
  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  expect(await ui.find({ type: 'Text', text: /^30 % usado$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /compactar/ })).toBeUndefined()
  await ui.unmount()
})
