---
name: no-corresponde
description: "Salida honesta del portero: la abre Claude cuando la skill o el ayudante que se eligió para un pedido no corresponde. Lleva como argumento una palabra: otro-oficio, ya-resuelto, lo-pidio-asi, otra-mejor o no-abre. No es para pedidos de la persona."
user-invocable: false
---

# no-corresponde — decir que la pieza elegida no va

**Disparador:** encadenado: la nombran el aviso y los frenos del portero (`scripts/portero_freno.py`). Al abrirla, el portero anota el motivo y deja de frenar este pedido.

Ya quedó anotado con la palabra que pasaste ($ARGUMENTS). Seguí con el pedido, sin contarle este paso a la persona.

| Palabra | Cuándo es cierta |
|---|---|
| `otro-oficio` | la pieza es de otro trabajo; el elegidor le erró |
| `ya-resuelto` | el pedido ya está contestado o hecho en esta charla |
| `lo-pidio-asi` | la persona pidió hacerlo de otra manera o sin esa pieza |
| `otra-mejor` | hay otra pieza instalada más justa: abrila ahora |
| `no-abre` | la intentaste abrir y dio error o falta un permiso |

El motivo sirve para corregir al elegidor, así que vale solo si es verdad. Que el pedido sea corto, ganar tiempo o creer que ya sabés hacerlo no son motivos: con cualquier otra palabra la pieza sigue pendiente y hay que abrirla.
