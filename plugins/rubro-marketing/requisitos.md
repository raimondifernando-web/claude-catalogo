# Requisitos — rubro-marketing

- `campaign-analytics` trae scripts de análisis: necesitan **Python 3** (solo biblioteca estándar). Sin Python, la skill calcula en la conversación.
- Las que hablan de herramientas de terceros (GA4, Meta, Google Ads, Search Console) funcionan con los datos que les pases; los conectores son opcionales y los activa cada uno en claude.ai.
- Ninguna pide claves en archivos ni en el chat.

- `revisar-perfiles` y `achicar-datos-grandes` instalan solas, la primera vez, su programa en una carpeta aparte, con cada archivo verificado por huella. En Mac usan `uv` (lo instala «Poner todo al día»); en Windows alcanza con **Python 3.12, 3.13 o 3.14** de python.org.
- **En Windows**, `py -3` en lugar de `python3`. Se prueba en cada cambio, en el Windows de GitHub, que lean bien los acentos y que arranquen sin las variables de tu sesión; la instalación completa y una búsqueda real todavía no se probaron ahí.
