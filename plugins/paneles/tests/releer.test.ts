import { expect, mock, test } from 'claude-code/testing'

// Lo que cuida: cada vuelta del reloj (5 s, en cada sesión abierta) no puede releer lo que no cambió ni volver a abrir git.
const AHORA = Date.UTC(2026, 9, 16, 15, 0, 0)
const MEDIDA = { context: { window: 1_000_000 }, rateLimits: [], changed: ['context' as const] }
const LINEA = JSON.stringify({ t: AHORA - 60_000, ev: 'start', tipo: 'agente', n: 'Explore', id: 'e1', s: 'abc' })

test('un registro sin cambios no se relee; si cambia el tamaño o la fecha, sí', async ($, on) => {
  mock.clock(on, { now: AHORA })
  mock.env(on, { HOME: '/casa' })
  const archivo = { name: '2026-10-16-abc.jsonl', kind: 'file', size: 100, mtimeMs: AHORA, isLink: false }
  let lecturas = 0
  on('session.measure', (_$, e) => ({ changed: e.changed }))
  on('ui.render', ($, e) => { const { Box } = $.ui.resolve(e); return h(Box, {}) })
  on('session.root', () => ({ value: '/casa' }) as never)
  on('ui.open', () => ({ value: { isPlaced: true } }) as never)
  on('process.run', () => ({ value: { exitCode: 128, stdout: '', stderr: 'fatal', isStdoutTruncated: false, isStderrTruncated: false } }) as never)
  on('fs.list', () => ({ value: [{ ...archivo }] }) as never)
  on('fs.read', (_$, e, next) => {
    if (!e.path.endsWith('.jsonl')) return next(e)
    lecturas++
    return { value: LINEA } as never
  })
  await $.session.measure(MEDIDA)
  expect(lecturas).toBe(1)
  await $.session.measure(MEDIDA)
  expect(lecturas).toBe(1)
  archivo.size = 200
  await $.session.measure(MEDIDA)
  expect(lecturas).toBe(2)
  archivo.mtimeMs = AHORA + 1000
  await $.session.measure(MEDIDA)
  expect(lecturas).toBe(3)
})

test('la raíz git de una carpeta se pregunta una sola vez', async ($, on) => {
  mock.clock(on, { now: AHORA })
  mock.env(on, { HOME: '/casa' })
  let preguntas = 0
  on('session.measure', (_$, e) => ({ changed: e.changed }))
  on('ui.render', ($, e) => { const { Box } = $.ui.resolve(e); return h(Box, {}) })
  on('session.root', () => ({ value: '/casa/repo' }) as never)
  on('session.cwd', () => ({ value: '/casa/repo' }) as never)
  on('ui.open', () => ({ value: { isPlaced: true } }) as never)
  on('fs.list', () => ({ value: [] }) as never)
  on('process.run', (_$, e) => {
    if (e.argv.includes('rev-parse')) preguntas++
    return { value: { exitCode: 0, stdout: '/casa/repo\n', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } } as never
  })
  await $.session.measure(MEDIDA)
  await $.session.measure(MEDIDA)
  await $.session.measure(MEDIDA)
  expect(preguntas).toBe(1)
})
