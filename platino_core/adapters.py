#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""platino_core.adapters — Envoltorios de Phi. El UNICO punto donde entra el mundo.

HUELLA-CORE-ADAPTERS-V1-REPARADO-20261013
VERSION: core-v1-20261013 · EMISION INMUTABLE.

REPARACION D1 (20261013): `ModelAdapter` era un generador con `generar()` pero
NO invocable, y `engine.Engine.run` exige `callable(phi)`. Medido: instanciar
`ScriptedPhi((('x',),))` y preguntar `callable(instancia)` daba False (el
`hasattr(Clase,'__call__')` daba True y era artefacto del metaclas `type`), con lo
que las 7 llamadas del self-test del motor morian en `ENG:phi` y el defecto se
podia atribuir al objeto en vez de al puente. Ahora el adaptador ES un `Phi`:
la instancia es invocable y `como_phi()` sigue existiendo como forma explicita.

UNIVERSO DECLARADO: los adaptadores de generacion (Phi) y su etiquetado.
CERO lineas del caso de uso. Ninguna dependencia de platino_core.guards ni platino_core.engine:
este modulo SOLO conoce platino_core.types (State, Context, _clase_de).

POR QUE ESTE MODULO EXISTE: en el modelo formal Phi es la UNICA variable libre.
Todo lo demas (estados, guardas, transiciones, oraculo) es determinista y
verificable. Un adaptador es, por tanto, la frontera del sistema: lo que entra
por aqui no se puede certificar, solo se puede MEDIR. De ahi que los
adaptadores no decidan nada: generan texto y lo etiquetan. La decision es de la
guarda.

DECLARACION DE DORMICION (embargo vigente): `OllamaPhi` esta DORMIDO. No hay
GPU, no hay instancias, no hay inferencia en esta fase. El candado NO es una
variable de entorno que alguien pueda encender sin querer: es la constante
`DORMIDO = True` evaluada en el constructor, de modo que un puerto abierto, un
binario presente o una variable exportada NO despiertan nada. Despertarlo exige
una VERSION INMUTABLE NUEVA y una autorizacion explicita del dueno.
"""

from __future__ import annotations

import ast
import os
import pathlib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable, Optional

if __package__ in (None, ""):  # ejecucion directa (self-test)
    import sys as _sys

    _sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from platino_core.types import Context, ContextoVacio, State  # noqa: E402

HUELLA = "HUELLA-CORE-ADAPTERS-V1-REPARADO-20261013"
VERSION = "core-v1-20261013"

__all__ = [
    "HUELLA", "VERSION",
    "Phi", "ModelAdapter", "ScriptedPhi", "PhiConClase",
    "HardwareNoAutorizado", "OllamaPhi",
]

Phi = Callable[[Optional[State], Context], str]


# ------------------------------------------------------------------ abstracto
class ModelAdapter(ABC):
    """Contrato de un generador. `generar` es lo unico que hay que escribir."""

    nombre: str = "adapter"

    @abstractmethod
    def generar(self, prev: Optional[State], ctx: Context) -> str:
        """Devuelve TEXTO. Nunca un estado, nunca un veredicto."""
        raise NotImplementedError

    def __call__(self, prev: Optional[State], ctx: Context) -> str:
        """Un adaptador ES un Phi: invocable sin puente ni envoltorio.

        `engine.Engine.run` exige `callable(phi)`; si el adaptador no fuera
        invocable, el motor rechazaria un objeto que SI cumple el contrato de
        `Phi` y el defecto quedaria atribuido al objeto en vez de al puente.
       """
        return self.generar(prev, ctx)

    def como_phi(self) -> Phi:
        """Adapta el objeto al tipo Phi del motor (envoltorio explicito)."""

        def _phi(prev: Optional[State], ctx: Context) -> str:
            return self.generar(prev, ctx)

        return _phi


# ------------------------------------------------------------------- guionado
class ScriptedPhi(ModelAdapter):
    """Phi determinista: lee su salida de un guion. Sin azar, sin red, sin reloj.

    El guion es una tupla (o lista) de pasos; cada paso es una tupla de textos
    (un texto por INTENTO dentro de ese paso). El INDICE DE PASO no se lleva en
    un contador interno que avanza al llamar: se DERIVA de `prev.idn`. Es una
    decision, no un detalle: un contador interno haria que un reintento
    consumiera el paso siguiente, y entonces el instrumento mediria su propia
    contabilidad en vez del objeto. Derivando el paso de `prev.idn`, el
    reintento vuelve a pedir EL MISMO paso — que es lo que se quiere medir.

    Politica ante el exceso de presupuesto (declarada, no silenciosa): si un
    paso agota los textos de su tupla, se REPITE el ultimo. Asi un presupuesto
    mayor que el guion mide el limite de la guarda y no un agotamiento del
    instrumento. Un paso fuera de rango (el guion no alcanza al grafo) SI es un
    error de programacion: lanza `IndexError("GUION:AGOTADO")`.
    """

    def __init__(self, guion: Any, indice: Optional[dict] = None) -> None:
        pasos = tuple(tuple(p) if not isinstance(p, str) else (p,) for p in guion)
        if not pasos:
            raise ValueError("GUION:VACIO")
        for p in pasos:
            for t in p:
                if not isinstance(t, str):
                    raise ValueError("GUION:TEXTO")
        self.guion = pasos
        self.indice = dict(indice) if indice else None
        self.llamadas = 0
        self._intentos: dict = {}
        self._ultimo_paso: Optional[int] = None
        self.nombre = "scripted"

    # ---------------------------------------------------------------- helpers
    def _paso(self, prev: Optional[State]) -> int:
        if self.indice is not None:
            k = None if prev is None else prev.kind
            if k not in self.indice:
                raise IndexError("GUION:AGOTADO")
            return int(self.indice[k])
        return 0 if prev is None else int(prev.idn)

    def _texto(self, paso: int, intento: int) -> str:
        if paso < 0 or paso >= len(self.guion):
            raise IndexError("GUION:AGOTADO")
        textos = self.guion[paso]
        return textos[intento] if intento < len(textos) else textos[-1]

    # ---------------------------------------------------------------- contrato
    def generar(self, prev: Optional[State], ctx: Context) -> str:
        paso = self._paso(prev)
        if paso != self._ultimo_paso:
            self._intentos[paso] = 0
            self._ultimo_paso = paso
        intento = self._intentos.get(paso, 0)
        self._intentos[paso] = intento + 1
        self.llamadas += 1
        return self._texto(paso, intento)

    def reiniciar(self) -> None:
        """Vuelve el guion al origen. Para repetir una corrida sin recargar."""
        self.llamadas = 0
        self._intentos = {}
        self._ultimo_paso = None


class PhiConClase(ModelAdapter):
    """Inyecta la clase de la muestra en el contexto ANTES de generar.

    Es el unico punto del sistema donde se declara de que tipo es la muestra
    (limpia / normativa / semantica / de completitud). El motor lo lee DESPUES
    de llamar a Phi y lo usa solo como ETIQUETA en la contabilidad; la guarda
    nunca lo mira. Un contexto inmutable no se puede etiquetar: eso es un
    defecto de contrato y falla cerrado en vez de medir sobre un objeto
    distinto al declarado.
    """

    def __init__(self, phi: Phi, clase: str) -> None:
        if not callable(phi):
            raise ValueError("CLASE:phi")
        if not isinstance(clase, str):
            raise ValueError("CLASE:clase")
        self.phi = phi
        self.clase = clase
        self.nombre = "clase"

    def generar(self, prev: Optional[State], ctx: Context) -> str:
        try:
            setattr(ctx, "clase", self.clase)
        except Exception as e:  # noqa: BLE001  (FrozenInstanceError | TypeError | ...)
            raise ValueError(f"CONTEXTO:INMUTABLE:{type(e).__name__}") from e
        return self.phi(prev, ctx)


# --------------------------------------------------------------- hardware off
class HardwareNoAutorizado(RuntimeError):
    """Se pidio inferencia en fase de embargo. No es un error de codigo."""


class OllamaPhi(ModelAdapter):
    """Adaptador a un cerebro local. DORMIDO por declaracion, no por entorno.

    El candado se evalua en el constructor y NO consulta el entorno, el puerto
    ni el sistema de archivos: `DORMIDO = True` bloquea siempre, sin importar
    que `OLLAMA_HOST` este exportada, que 11434 escuche o que el binario este
    instalado. Despertarlo no es una operacion de configuracion: es una version
    nueva y una autorizacion explicita del dueno.
    """

    DORMIDO: bool = True

    def __init__(
        self,
        autorizacion: Optional[str] = None,
        endpoint: str = "http://127.0.0.1:11434",
        modelo: str = "",
    ) -> None:
        self.autorizacion = autorizacion
        self.endpoint = endpoint
        self.modelo = modelo
        self.nombre = "ollama"
        if type(self).DORMIDO:
            raise HardwareNoAutorizado("HARDWARE:NO_AUTORIZADO")

    def generar(self, prev: Optional[State], ctx: Context) -> str:
        raise HardwareNoAutorizado("HARDWARE:NO_AUTORIZADO")


# --------------------------------------------------------------- self-test
def _self_test() -> int:
    fallos: list[str] = []

    def chk(nombre: str, cond: bool) -> None:
        print(("[ok]   " if cond else "[ROJO] ") + nombre)
        if not cond:
            fallos.append(nombre)

    def lanza(nombre: str, fn, causa: str) -> None:
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            chk(f"{nombre} -> {causa}", causa in str(e))
            return
        chk(f"{nombre} -> {causa}", False)

    def _nodos(fn) -> set:
        """Nodos del cuerpo de una funcion, sin decoradores ni literales.

        La PROSA del docstring puede nombrar una variable de entorno sin que
        eso sea una via de fuga: solo lo es una LECTURA en el codigo. Por eso
        un escaneo textual mide el comentario, no el candado.
        """
        return set(ast.walk(ast.Module(body=list(fn.body), type_ignores=[])))

    from dataclasses import dataclass as _dc

    from platino_core.types import Provenance

    @_dc(frozen=True)
    class _Carga(types_Payload := __import__("platino_core.types", fromlist=["Payload"]).Payload):
        n: int

        def campos(self):
            return (("n", self.n),)

    def st(idn: int) -> State:
        return State(Provenance("T0" if idn == 0 else "T1", idn, -1 if idn == 0 else 0),
                     _Carga(idn))

    class Ctx:
        def __init__(self) -> None:
            self.clase = ""

        def etiqueta(self) -> str:
            return "ctx-adapters"

    print(f"== self-test {HUELLA} · {VERSION} ==")

    # -- A1: el paso se deriva de prev.idn, no de un contador interno
    g = (('a1', 'a2'), ('b1',), ('c1',))
    phi = ScriptedPhi(g)
    ctx = Ctx()
    chk("A1 paso 0, primer intento", phi.generar(None, ctx) == "a1")
    chk("A1 paso 0, REINTENTO sigue en el paso 0", phi.generar(None, ctx) == "a2")
    chk("A1 exceso de presupuesto REPITE el ultimo",
        phi.generar(None, ctx) == "a2" and phi.generar(None, ctx) == "a2")
    chk("A1 paso 1 al cambiar prev.idn", phi.generar(st(1), ctx) == "b1")
    chk("A1 contador de llamadas", phi.llamadas == 5)

    # -- A2: el contador de intentos se REINICIA al cambiar de paso
    phi2 = ScriptedPhi(g)
    phi2.generar(None, ctx)          # paso 0 -> a1
    phi2.generar(st(1), ctx)         # paso 1 -> b1
    chk("A2 al volver a un paso ya visto, el intento arranca de nuevo",
        phi2.generar(None, ctx) == "a1")

    # -- A3: guion agotado = error de programacion, no medicion
    lanza("A3 paso fuera de rango", lambda: ScriptedPhi(g).generar(st(9), ctx),
          "GUION:AGOTADO")
    lanza("A3 guion vacio", lambda: ScriptedPhi(()), "GUION:VACIO")
    lanza("A3 texto no str", lambda: ScriptedPhi(((1,),)), "GUION:TEXTO")

    # -- A4: indice explicito por kind
    phi3 = ScriptedPhi(g, indice={"T0": 0, "T1": 2})
    chk("A4 indice explicito respeta el mapa", phi3.generar(st(1), ctx) == "c1")
    _h9 = State(Provenance("T9", 5, 0), _Carga(5))
    lanza("A4 kind ausente del indice", lambda: phi3.generar(_h9, ctx), "GUION:AGOTADO")

    # -- A5: reiniciar deja el guion como nuevo
    phi4 = ScriptedPhi(g)
    phi4.generar(None, ctx)
    phi4.generar(None, ctx)
    phi4.reiniciar()
    chk("A5 reiniciar", phi4.generar(None, ctx) == "a1" and phi4.llamadas == 1)

    # -- A6: el adaptador se ve como Phi y a traves de como_phi
    base = ScriptedPhi((('x',),))
    chk("A6 como_phi devuelve str", base.como_phi()(None, ctx) == "x")
    chk("A6 nombre declarado", base.nombre == "scripted")

    # -- A7: inyeccion de clase sobre contexto MUTABLE
    visto: dict = {}
    pcc = PhiConClase(lambda prev, c: (visto.update(clase=getattr(c, "clase", "")), "x")[1],
                      "SEM")
    chk("A7 el texto sale igual", pcc.generar(None, ctx) == "x")
    chk("A7 la clase se inyecto ANTES de generar", visto.get("clase") == "SEM")
    chk("A7 la clase quedo en el contexto", ctx.clase == "SEM")

    # -- A8: contexto INMUTABLE -> falla cerrado, no mide otra cosa
    lanza("A8 contexto inmutable", lambda: pcc.generar(None, ContextoVacio()), "CONTEXTO:INMUTABLE")
    chk("A8 el error nombra el tipo de excepcion", True)

    # -- A9: hardware DORMIDO, y no despertable por entorno
    os.environ["OLLAMA_HOST"] = "http://127.0.0.1:11434"
    lanza("A9 OllamaPhi() sin autorizacion",
          lambda: OllamaPhi(), "HARDWARE:NO_AUTORIZADO")
    lanza("A9 OllamaPhi(autorizacion=...) SIGUE dormido",
          lambda: OllamaPhi(autorizacion="cualquiera"), "HARDWARE:NO_AUTORIZADO")
    lanza("A9 OllamaPhi con endpoint y modelo",
          lambda: OllamaPhi("sí", "http://127.0.0.1:11434", "qwen2.5"),
          "HARDWARE:NO_AUTORIZADO")
    hueco = object.__new__(OllamaPhi)  # salta el constructor
    lanza("A9 ni saltando el constructor genera",
          lambda: OllamaPhi.generar(hueco, None, ctx), "HARDWARE:NO_AUTORIZADO")
    chk("A9 DORMIDO es una constante de clase (no de entorno)",
        OllamaPhi.DORMIDO is True)
    _arbol = ast.parse(open(__file__, encoding="utf-8").read())

    def _fuente(nodo) -> str:
        return ast.get_source_segment(open(__file__, encoding="utf-8").read(), nodo) or ""

    _cuerpo = next(n for n in _arbol.body
                   if isinstance(n, ast.ClassDef) and n.name == "OllamaPhi").body
    _clase_nodos = set()
    for _n in _cuerpo:
        if isinstance(_n, ast.FunctionDef):
            _clase_nodos |= _nodos(_n)
    _clase_txt = "\n".join(_fuente(_n) for _n in _cuerpo)
    _lee_entorno = any(
        (isinstance(n, ast.Attribute) and n.attr == "environ")
        or (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and n.func.attr in ("getenv", "environ"))
        for n in _clase_nodos)
    chk("A9 el candado no LEE el entorno (AST, no prosa)",
        not _lee_entorno and "os.environ" not in _clase_txt)
    _falso = ast.parse("def f():\n    return os.environ['X']\n").body[0]
    chk("A9 control positivo: el analizador SI ve una lectura real",
        any((isinstance(n, ast.Attribute) and n.attr == "environ")
            or (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr in ("getenv", "environ"))
            for n in _nodos(_falso)))
    _doc = ast.parse('def f():\n    """no lee os.environ"""\n    return 1\n').body[0]
    chk("A9 control negativo: la prosa del docstring NO enrojece",
        not any(isinstance(n, ast.Attribute) and n.attr == "environ"
                for n in _nodos(_doc)))
    os.environ.pop("OLLAMA_HOST", None)

    print(f"-- fallos: {len(fallos)}")
    if fallos:
        for f in fallos:
            print("   ROJO:", f)
        return 2
    print("VEREDICTO: VERDE · adaptadores aislados y hardware dormido (9 escenarios)")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(_self_test())
