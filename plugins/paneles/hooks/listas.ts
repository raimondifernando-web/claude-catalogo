// Listas cortas: al abrir una sesión, Claude Code le escribe a Claude la lista de herramientas de tus conectores y la de
// ayudantes, repitiendo en cada renglón el nombre del conector o el mismo juego de permisos. Acá se escribe una sola vez.
// Disparador: automático, en toda sesión con el paquete `paneles` prendido (salvo Windows, ver `activo`).
//
// Solo reescribe esas dos listas. No usa red, archivos ni procesos. Sin reloj ni azar: la misma
// entrada da siempre la misma salida (si cambiara entre turnos rompería la caché).
// Ante cualquier duda (forma desconocida, no se puede reconstruir, no achica) pasa la original.
import type { EngineInterface, Register } from 'claude-code'

const NOMBRE = /^mcp__[A-Za-z0-9_-]+$/
const GRUPO = /^(mcp__[A-Za-z0-9_-]+__)\{([A-Za-z0-9_,-]+)\}$/

export const AVISO_NOMBRES =
  'Names that share a server are written once: mcp__srv__{a,b} means the tools mcp__srv__a and mcp__srv__b. Always pass the full name to ToolSearch and when calling.\n'

const CABECERA_AYUDANTES = 'Available agent types for the Agent tool:'
export const AVISO_PERMISOS =
  'Repeated tool sets of the agent list below are written once. A code such as (T1) at the end of an entry means "(Tools: …)" with the set listed here:\n'
// Solo listas de nombres de herramientas, sin frases: el juego sube al encabezado, y un ayudante de
// terceros no debe poder poner ahí texto suyo que se lea como instrucción.
const UNO = String.raw`[\w.:*-]+(?:\([\w.:*-]+(?:, [\w.:*-]+)*\))?`
const JUEGO = String.raw`(?:All tools(?: except ${UNO}(?:, ${UNO})*)?|${UNO}(?:, ${UNO})*)`
const PERMISOS = new RegExp(String.raw` \(Tools: (${JUEGO})\)$`, 'gm')

export function expandirNombres(texto: string): string {
  const cuerpo = texto.startsWith(AVISO_NOMBRES) ? texto.slice(AVISO_NOMBRES.length) : texto
  return cuerpo
    .split('\n')
    .flatMap(linea => {
      const grupo = GRUPO.exec(linea)
      return grupo ? grupo[2]!.split(',').map(nombre => grupo[1] + nombre) : [linea]
    })
    .join('\n')
}

/** Junta las líneas seguidas «mcp__conector__x» en una sola «mcp__conector__{x,y}». */
export function compactarNombres(texto: string): string {
  const salida: string[] = []
  let prefijo = ''
  let partes: string[] = []
  const soltar = () => {
    if (partes.length === 1) salida.push(prefijo + partes[0])
    if (partes.length > 1) salida.push(`${prefijo}{${partes.join(',')}}`)
    partes = []
    prefijo = ''
  }
  for (const linea of texto.split('\n')) {
    const corte = NOMBRE.test(linea) ? linea.indexOf('__', 5) : -1
    if (corte < 0 || corte + 2 === linea.length) {
      soltar()
      salida.push(linea)
      continue
    }
    const deEsta = linea.slice(0, corte + 2)
    if (deEsta !== prefijo) {
      soltar()
      prefijo = deEsta
    }
    partes.push(linea.slice(corte + 2))
  }
  soltar()
  const corto = AVISO_NOMBRES + salida.join('\n')
  return corto.length < texto.length && expandirNombres(corto) === texto ? corto : texto
}

export function expandirPermisos(texto: string): string {
  const inicio = texto.indexOf('\n' + CABECERA_AYUDANTES)
  if (!texto.startsWith(AVISO_PERMISOS) || inicio < 0) return texto
  const codigos = new Map<string, string>()
  for (const linea of texto.slice(AVISO_PERMISOS.length, inicio).split('\n')) {
    const par = /^(T\d+) = (.*)$/.exec(linea)
    if (par) codigos.set(par[1]!, par[2]!)
  }
  return texto
    .slice(inicio + 1)
    .replace(/ \((T\d+)\)$/gm, (todo, codigo: string) =>
      codigos.has(codigo) ? ` (Tools: ${codigos.get(codigo)})` : todo,
    )
}

/**
 * Escribe una sola vez cada juego de permisos repetido. Solo en la lista inicial: las tandas
 * posteriores pasan enteras, para que un código nunca signifique dos cosas en la conversación.
 */
export function compactarPermisos(texto: string): string {
  if (!texto.startsWith(CABECERA_AYUDANTES)) return texto
  const veces = new Map<string, number>()
  for (const m of texto.matchAll(PERMISOS)) veces.set(m[1]!, (veces.get(m[1]!) ?? 0) + 1)
  const repetidos = [...veces].filter(([juego, n]) => n > 1 && juego.length > 9).map(([juego]) => juego)
  if (repetidos.length === 0) return texto
  const codigos = new Map(repetidos.map((juego, i) => [juego, `T${i + 1}`]))
  const leyenda = repetidos.map(juego => `${codigos.get(juego)} = ${juego}\n`).join('')
  const cuerpo = texto.replace(PERMISOS, (todo, juego: string) =>
    codigos.has(juego) ? ` (${codigos.get(juego)})` : todo,
  )
  const corto = AVISO_PERMISOS + leyenda + '\n' + cuerpo
  return corto.length < texto.length && expandirPermisos(corto) === texto ? corto : texto
}

export function reescribir(texto: string, compactar: (texto: string) => string): string {
  try {
    return compactar(texto)
  } catch {
    return texto
  }
}

/**
 * ¿Corre en esta computadora? En Windows queda apagado hasta probarlo en una de verdad, y se apaga en
 * cualquiera con PANELES_LISTAS=0. Ante un error al preguntar, no se toca nada.
 */
async function activo($: EngineInterface): Promise<boolean> {
  try {
    if (((await $.env.get('OS')) ?? '').toLowerCase().includes('windows')) return false
    return (await $.env.get('PANELES_LISTAS')) !== '0'
  } catch {
    return false
  }
}

export function registrarListas(on: Parameters<Register>[0]) {
  on('prompt.attachment', { type: 'deferred_tools_delta' }, async ($, e, next) => {
    const r = await next(e)
    return r.text === null || !(await activo($)) ? r : { ...r, text: reescribir(r.text, compactarNombres) }
  }).catch(($, e, next) => next(e))
  on('prompt.attachment', { type: 'agent_listing_delta' }, async ($, e, next) => {
    const r = await next(e)
    return r.text === null || !(await activo($)) ? r : { ...r, text: reescribir(r.text, compactarPermisos) }
  }).catch(($, e, next) => next(e))
}
