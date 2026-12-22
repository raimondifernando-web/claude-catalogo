Fuente: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6.md (consultada 2026-12-22)
- Conservá los prompts de Opus 5.5 y tocá solo donde veas una conducta nueva. Cambiá el system prompt solo en conversaciones nuevas: editarlo a mitad da error 400.
- Arrancá en effort medium (default) y probá tus niveles: un mismo nivel no piensa lo mismo que en 5.5.
- Escribe más corto: para trabajo detallado (legal, informes completos) pedí que no omita puntos; no lo pongas por defecto, alarga y encarece.
- Fuera de código puede leer de más: pedile salidas de herramientas chicas y búsquedas acotadas.
- Puede usar herramientas antes de contar el plan: si lo querés primero, pedí una o dos frases de plan y avisos en cada parte grande.
- Si frena a preguntar de más, decí cuándo seguir y cuándo consultar; lo que deba cumplirse siempre, controlalo además en la aplicación.
- API: pide retención de datos de 30 días (salvo ZDR habilitado), y puede terminar con stop_reason schema_enforcement_failed en salidas estructuradas.
