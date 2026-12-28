---
name: no-corresponde
description: "Salida honesta del portero: la abre Claude cuando la skill o el ayudante que se eligió para un pedido no corresponde. Lleva como argumento una palabra (otro-oficio, ya-resuelto, lo-pidio-asi, otra-mejor o no-abre) y la razón en una frase. No es para pedidos de la persona."
user-invocable: false
---

# no-corresponde — decir que la pieza elegida no va

**Disparador:** encadenado: la nombran el aviso y los frenos del portero (`scripts/portero_freno.py`). Antes de que se abra, otro modelo lee el pedido, la pieza y la razón: si no es cierta, no se abre y la pieza sigue pendiente.

Si estás leyendo esto, el motivo valió ($ARGUMENTS) y quedó anotado. Seguí con el pedido, sin contarle este paso a la persona.

| Palabra | Cuándo es cierta |
|---|---|
| `otro-oficio` | la pieza es de otro trabajo; el elegidor le erró |
| `ya-resuelto` | el pedido ya está contestado o hecho en esta charla |
| `lo-pidio-asi` | la persona pidió hacerlo de otra manera o sin esa pieza |
| `otra-mejor` | hay otra pieza instalada más justa: poné su nombre en la razón y abrila ahora, que pasa a ser la pendiente |
| `no-abre` | la intentaste abrir y dio error o falta un permiso (se comprueba con el intento) |

El motivo sirve para corregir al elegidor, así que vale solo si es verdad. Que el pedido sea corto, ganar tiempo o creer que ya sabés hacerlo no son motivos: la pieza sigue pendiente y hay que abrirla.
