# Nota local — se lee junto con SKILL.md

Toca: SKILL.md (ejecución con `direct`) y WORKFLOW_GUIDE.md (n8n_executions y ejemplos de evaluaciones).

1. **No pidas una ejecución solo con `id`, ni con `mode` `summary`, `error` o `full`:** traen datos (clientes y claves) y el
   freno del paquete `metodo` los frena.
2. **Forma segura:** primero leé el flujo para saber los nombres de los nodos (no la ejecución) y después
   `n8n_executions({action: "get", id: executionId, mode: "filtered", nodeNames: ["<nodo posterior>"]})`, sin `includeInputData`.
3. Para ver solo la estructura, sin datos: `mode: "preview"`.
