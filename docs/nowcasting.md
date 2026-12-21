# Buri Tempo — Nowcasting 0–120 min (Etapa 07)

Três métodos em CPU sobre grades locais (sem bordas periódicas):
- `persistence`: mantém o último quadro válido.
- `translation`: estima deslocamento `(dx, dy)` por menor erro quadrático entre quadros consecutivos e projeta **para onde** o eco se desloca.
- `local_blocks`: projeção experimental local por blocos.

Horizontes: `+15, +30, +45, +60, +90, +120 min`. Métricas contra persistência: `POD`, `FAR`, `CSI`, `MAE`, `FSS`.
