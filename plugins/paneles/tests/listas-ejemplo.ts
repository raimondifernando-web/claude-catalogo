// Listas inventadas con la misma forma que las del programa (nombres de conectores y ayudantes que no existen).
const id = (n: number) => `${String(n).repeat(8)}-2222-3333-4444-555555555555`
const conector = (nombre: string, cuantas: number) =>
  Array.from({ length: cuantas }, (_, i) => `mcp__${nombre}__accion_${i}_de-prueba`)

export const HERRAMIENTAS = [
  ['CronCreate', 'EnterPlanMode', ...conector(id(1), 60), ...conector('plugin_ejemplo_uno', 25), 'WebSearch', ...conector(id(2), 1), ...conector('ejemplo-dos', 12)].join('\n'),
  conector(id(3), 40).join('\n'),
  ['Monitor', ...conector('ejemplo-tres', 2)].join('\n'),
]

const LARGO = 'Read, Write, Edit, Bash, Glob, Grep, WebFetch, WebSearch, Skill'
const ayudante = (i: number) =>
  [
    `- ejemplo-a${i}: Hace una cosa (con paréntesis) y «otra». (Tools: ${LARGO})`,
    `- ejemplo-b${i}: Solo lee.\n<example>\nuser: "x"\n</example> (Tools: All tools except Write, Edit, mcp__ejemplo__*)`,
    `- ejemplo-c${i}: Con lista propia ${i}. (Tools: Read, Agent(ejemplo:a${i}, ejemplo:b${i}))`,
    `- ejemplo-d${i}: Todo. (Tools: *)`,
  ].join('\n')

export const AYUDANTES = `Available agent types for the Agent tool:\n${Array.from({ length: 15 }, (_, i) => ayudante(i)).join('\n')}\n\nWhen you launch multiple agents, send them in a single message.`
export const AYUDANTES_DESPUES = `New agent types are now available for the Agent tool:\n${ayudante(99)}`
