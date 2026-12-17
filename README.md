# platino-core

Núcleo determinista de memoria causal en Python: tipos marcados, cotas abstractas y guardas verificables.

Espejo público del subárbol `platino_core/` de `alexisromtz-lab/platino-labs` (versión 0.1.3;
base tag `v0.1.3` más `git_blob.py` y el pin de `setuptools` corregido del árbol vigente),
licencia Apache-2.0. `platino-labs` permanece privado; este repo expone sólo el paquete y su
metadata para que los pins de CI resuelvan por git tag sin registro privado ni token.

- Contrato espejo en JS: [`alexisromtz-lab/platino-core-js`](https://github.com/alexisromtz-lab/platino-core-js) (`@platino/core`, puerto 1:1 de `guards`/`bounds`).
- Depósito público de referencia: DOI `10.5281/zenodo.23459449` (concepto, v0.1.2).

## Instalación

```bash
pip install "platino-core @ git+https://github.com/alexisromtz-lab/platino-core@v0.1.3"
```

Python >= 3.10, sin dependencias externas obligatorias.
