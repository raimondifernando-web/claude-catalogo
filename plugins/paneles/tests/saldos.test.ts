import { expect, mock, test } from 'claude-code/testing'
import type { On } from 'claude-code'

import { calcularOtras, calcularSaldos, colorSaldo } from '../hooks/register'

// Saldos de pago por uso y cupo de otras IA en el panel «Uso y actividad». Los archivos los escribe
// metodo/scripts/saldos-ia.py en <CEREBRO_HOME o ~/.cerebro>; el panel solo los lee.
const AHORA = Date.parse('2026-10-10T13:00:00Z')
const S = AHORA / 1000

const PANEL = {
  component: 'Pane' as const,
  requestId: 'medidor-uso',
  props: { title: 'Uso y actividad', isFocused: false, bodyColumns: 40, placement: 'dock' as const, scroll: { offset: 0, bodyRows: 60 }, view: {} },
}

function fondo(on: On, archivos: Record<string, string>, env: Record<string, string> = { HOME: '/casa' }, vistos: string[] = []) {
  mock.clock(on, { now: AHORA })
  mock.env(on, env)
  on('ui.render', ($, e) => {
    const { Box } = $.ui.resolve(e)
    return h(Box, {})
  })
  on('session.measure', (_$, e) => ({ changed: e.changed }))
  on('session.usage', () => ({ value: { startedAt: 0, rateLimits: [], context: { window: 1_000_000 } } }) as never)
  on('fs.read', (_$, e) => {
    vistos.push(e.path)
    if (e.path in archivos) return { value: archivos[e.path] } as never
    throw new Error('ENOENT')
  })
}

async function medir($: any) { // eslint-disable-line @typescript-eslint/no-explicit-any
  await $.session.measure({ context: { tokens: 1000, window: 1_000_000, percent: 1 }, rateLimits: [], changed: ['context'] })
}

const vigente = { calculado_epoch: S - 60, valido_hasta_epoch: S + 3 * 3600 }

const SALDOS = JSON.stringify({
  escritor: 'metodo/saldos-ia',
  proveedores: {
    perplexity: { ...vigente, estado: 'ok', color: 'verde', saldo: 12.5, saldo_vigente: true, saldo_edad_s: 7140, sonda_edad_s: 60, base_usd: 20, base_fuente: 'último saldo leído a mano', detalle: 'gastó ~US$1.20 en 30 días · 8 consultas (estimado)' },
    openrouter: { ...vigente, estado: 'agotado', color: 'rojo', saldo_ultimo: -0.4, sonda_edad_s: 60 },
    claude: { ...vigente, estado: 'ok', color: 'gris', cuenta: false, local_hoy_usd: 0.3, local_mes_usd: 4.1, local_rotulo: 'claude-api en esta computadora', saldo_estimado_usd: 15.9, base_usd: 20, anotado_epoch: S - 5 * 86400, base_fuente: 'crédito anotado en claude-api menos lo gastado por claude-api en esta computadora' },
  },
})

const CODEX = JSON.stringify({ ts: S - 600, five_hour: { pct: 40, resets_at: S + 7200 }, seven_day: { pct: 12, resets_at: S + 4 * 86400 } })

test('con saldos y cupo de Codex: muestra cada IA con su monto, su edad y «sin dato» en la que no tiene llave', async ($, on) => {
  fondo(on, { '/casa/.cerebro/saldos-ia.json': SALDOS, '/casa/.cerebro/cupo-codex.json': CODEX })
  await medir($)
  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  console.log(JSON.stringify((await ui.findAll({ type: 'Text' })).map(x => x.text ?? x.props)))
  expect(await ui.find({ type: 'Text', text: /Saldos de pago por uso/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^US\$12,50 · hace 2 h$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /queda 63 % de US\$20,00 último saldo leído a mano/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /gastó ~US\$1.20 en 30 días/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^agotado · -US\$0,40/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /~US\$15,90 \(estimado\)/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /hoy US\$0,30 · mes US\$4,10 \(claude-api en esta computadora\)/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^Gemini API$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^sin dato$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^Codex · 5 horas$/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^40 %$/ })).toBeDefined()
  const barras = (await ui.findAll({ type: 'Svg' })).map(x => String(x.props.alt))
  expect(barras).toContain('OpenRouter: agotado · -US$0,40 · hace 2 min')
  expect(await ui.find({ type: 'Text', text: /rror|undefined|NaN/ })).toBeUndefined()
  await ui.unmount()

  const t = await $.ui.mount({ plugin: 'paneles', surface: 'terminal', ...PANEL })
  expect(await t.find({ type: 'Text', text: /Perplexity: US\$12,50 · hace 2 h/ })).toBeDefined()
  expect(await t.find({ type: 'Text', text: /Codex · semana 12 %/ })).toBeDefined()
  await t.unmount()
})

test('sin ninguna llave (lo que deja saldos-ia.py en una computadora nueva): las cuatro filas, «sin dato», sin errores', async ($, on) => {
  const nuevo = JSON.stringify({
    escritor: 'metodo/saldos-ia',
    proveedores: { claude: { ...vigente, estado: 'sin dato', color: 'gris', cuenta: false, local_hoy_usd: null, local_mes_usd: null, local_rotulo: 'claude-api en esta computadora', motivo: 'todavía no se usó claude-api en esta computadora' } },
  })
  fondo(on, { '/casa/.cerebro/saldos-ia.json': nuevo })
  await medir($)
  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  for (const n of ['Gemini API', 'OpenRouter', 'Perplexity', 'Claude API']) {
    expect(await ui.find({ type: 'Text', text: new RegExp(`^${n}$`) })).toBeDefined()
  }
  expect((await ui.findAll({ type: 'Text', text: /^sin dato$/ })).length).toBe(3)
  expect(await ui.find({ type: 'Text', text: /todavía no se usó claude-api/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /Codex|rror|undefined|NaN/ })).toBeUndefined()
  await ui.unmount()
})

test('sin archivos (todavía no corrió nada): no aparece la sección ni ningún error', async ($, on) => {
  fondo(on, {})
  await medir($)
  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  expect(await ui.find({ type: 'Text', text: /Saldos|Codex|Gemini|rror/ })).toBeUndefined()
  await ui.unmount()
})

test('archivo roto: el panel sigue andando sin la sección', async ($, on) => {
  fondo(on, { '/casa/.cerebro/saldos-ia.json': '{roto', '/casa/.cerebro/cupo-codex.json': '[]' })
  await medir($)
  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  expect(await ui.find({ type: 'Text', text: /Contexto/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /Saldos|Codex|rror/ })).toBeUndefined()
  await ui.unmount()
})

test('respeta CEREBRO_HOME (la misma carpeta que lee el radar)', async ($, on) => {
  fondo(on, { '/otra/saldos-ia.json': SALDOS }, { CEREBRO_HOME: '/otra/' })
  await medir($)
  const ui = await $.ui.mount({ plugin: 'paneles', surface: 'desktop', ...PANEL })
  expect(await ui.find({ type: 'Text', text: /^US\$12,50/ })).toBeDefined()
  await ui.unmount()
})

test('en Windows (sin HOME) lee de USERPROFILE', async ($, on) => {
  const vistos: string[] = []
  fondo(on, { 'C:\\Users\\ana/.cerebro/saldos-ia.json': SALDOS }, { HOME: '', USERPROFILE: 'C:\\Users\\ana' }, vistos)
  await medir($)
  // En la Mac el motor de pruebas toma «C:\…» como relativa y le antepone la carpeta: se mira cómo termina.
  expect(vistos.some(v => v.endsWith('C:\\Users\\ana/.cerebro/saldos-ia.json'))).toBe(true)
})

test('un dato vencido nunca se muestra como actual', () => {
  const viejo = JSON.stringify({ proveedores: { perplexity: { estado: 'ok', saldo: 9, calculado_epoch: S - 5 * 3600, valido_hasta_epoch: S - 2 * 3600 } } })
  const filas = calcularSaldos(viejo, S)
  const px = filas.find(f => f.nombre === 'Perplexity')!
  expect(px.texto).toBe('sin dato (último dato hace 5 h)')
  expect(px.pct).toBeUndefined()
  expect(filas.length).toBe(4)
})

test('sin base de comparación no hay barra; un saldo negativo va en rojo', () => {
  const t = JSON.stringify({ proveedores: { openrouter: { ...vigente, estado: 'ok', color: 'verde', saldo: -2, sonda_edad_s: 0 } } })
  const or = calcularSaldos(t, S).find(f => f.nombre === 'OpenRouter')!
  expect(or.pct).toBeUndefined()
  expect(or.tono).toBe('rojo')
})

test('el mod de Fer (llave Admin de la cuenta) sigue leyéndose igual', () => {
  const t = JSON.stringify({ proveedores: { claude: { ...vigente, estado: 'ok', cuenta: true, sonda_edad_s: 60, gasto_hoy_usd: 1, gasto_mes_usd: 7, local_hoy_usd: 0.5, local_mes_usd: 2 } } })
  const c = calcularSaldos(t, S).find(f => f.nombre === 'Claude API')!
  expect(c.texto).toBe('hoy US$1,00 · mes US$7,00 (cuenta) · hace 2 min')
  expect(c.detalles).toEqual(['hoy US$0,50 · mes US$2,00 (solo lo gastado por scripts de esta Mac)'])
})

test('cupo de otras IA: vencido marca «viejo»; porcentaje imposible o archivo roto no aparece', () => {
  const r = calcularOtras([JSON.stringify({ ts: S - 30 * 3600, pct: 55 }), JSON.stringify({ ts: S, pct: 140 })], AHORA)
  expect(r.length).toBe(1)
  expect(r[0]!.viejo).toBe(true)
  expect(calcularOtras(['{roto', undefined], AHORA)).toEqual([])
})

test('los textos del archivo no traen caracteres de control', () => {
  const t = JSON.stringify({ proveedores: { perplexity: { ...vigente, estado: 'ok', sonda_edad_s: 0, detalle: 'gasto\u0007\u001b[31m rojo' } } })
  const px = calcularSaldos(t, S).find(f => f.nombre === 'Perplexity')!
  expect(px.detalles).toEqual(['gasto [31m rojo'])
})

test('el saldo con plata (tono verde) se pinta verde y no gris; la barra de lo gastado sigue gris', () => {
  expect(colorSaldo('verde')).toBe('#30D158')
  expect(colorSaldo('rojo')).toBe('#ec5646')
  expect(colorSaldo('amarillo')).toBe('#f2a33c')
  expect(colorSaldo('gris')).toBeUndefined()
})
