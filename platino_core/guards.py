#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""platino_core.guards — Guardas LOCALES vs RELACIONALES · retorno tipado Result.

HUELLA-CORE-GUARDS-20261013
VERSION: core-v1-20261013 · EMISION INMUTABLE.

UNIVERSO DECLARADO: la maquinaria de admision (particion de las guardas de
invariante, veredicto tipado, composicion con causa unica). CERO lineas del
caso de uso.

CRITERIO DE CLASE (ratificado: manda la DEPENDENCIA, no el nombre):
  LOCAL      el veredicto se decide con (texto, candidato) — validacion
             intra-nodo. "la suma de las patas del candidato da cero" es LOCAL:
             no necesita el estado previo para enunciarse.
  RELATIONAL exige ademas el estado PREVIO para enunciar una diferencia.
             "el saldo candidato == saldo previo + delta" es RELATIONAL: sin
             previo no se puede ni escribir la proposicion.

El ESQUEMA (errores de forma y de parseo) NO vive aqui: vive en el constructor
de la transicion (engine.Constructor), porque sin estado construido no hay nada
que guardar. Esa separacion es la que hace que el brazo sin guarda y los brazos
con guarda compartan el MISMO esquema, y por tanto que la diferencia entre
brazos mida el efecto de la guarda y del repliegue, no el del parseo.

FAIL-CLOSED, con causa distinguible:
  - predicado que lanza        -> Err("<nombre>:EXC")     (rojo por excepcion)
  - predicado que devuelve     -> Err("<nombre>")         (rojo por invariante)
    algo que no es True
Un rojo por excepcion NO es un rojo por invariante: la causa es la que dice que
defecto se midio. El predicado debe devolver True por IDENTIDAD, no por
veracidad: un valor veraz que no sea True no admite.

La capa de TOLERANCIA (HUELLA_TOL) es ADITIVA: no crea un segundo camino de
admision. `Tolerancia` se DERIVA de platino_core.bounds —analizador estatico de cotas
duras— y entra por el DATO (`Peticion.tol`), de modo que `Regla.evaluar` y
`CompositeGuard.evaluar` se reutilizan sin cambiar su semantica. Sin Tolerancia
el veredicto numerico es un RECHAZO con causa: NO existe epsilon por defecto, y
ninguna constante numerica sustituye a una tolerancia medida.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional, Protocol, Union, runtime_checkable

if __package__ in (None, ""):  # ejecucion directa (self-test)
    import pathlib as _pl
    import sys as _sys

    _sys.path.insert(0, str(_pl.Path(__file__).resolve().parents[1]))

from platino_core.types import State  # noqa: E402
import platino_core.bounds as _bd  # noqa: E402  (modulo, jamas simbolos: anti-fusion)

HUELLA = "HUELLA-CORE-GUARDS-20261013"
HUELLA_TOL = "HUELLA-CORE-GUARDS-TOL-DESDE-BOUNDS-20261013"
VERSION = "core-v2-20261013"

__all__ = [
    "HUELLA", "VERSION",
    "GuardKind", "GuardViolation", "Ok", "Err", "Result",
    "Peticion", "Guard", "Regla", "CompositeGuard",
    "es_ok", "es_err", "causa_de", "estado_de", "violacion_de",
    "HUELLA_TOL", "Tolerancia", "regla_cerca_de", "regla_exacta",
    "tol_de_cota", "tol_de_forma", "tol_de_entero", "universo_declarado",
]


# ------------------------------------------------------------------- clase
class GuardKind(Enum):
    """Dependencia del veredicto: intra-nodo (LOCAL) o contra el previo."""

    LOCAL = "LOCAL"
    RELATIONAL = "RELATIONAL"


@dataclass(frozen=True)
class GuardViolation:
    """Causa tipada de un rechazo.

    causa   : etiqueta estable y unica ("DOMINIO:REGLA", "FORMA:JSON", ...)
    kind    : de que clase era la guarda que rechazo
    es_forma: True si el rechazo es de ESQUEMA (forma), no de invariante
    """

    causa: str
    kind: GuardKind = GuardKind.LOCAL
    es_forma: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.causa, str) or not self.causa:
            raise ValueError("GV:causa")
        if not isinstance(self.kind, GuardKind):
            raise ValueError("GV:kind")
        if not isinstance(self.es_forma, bool):
            raise ValueError("GV:es_forma")


@dataclass(frozen=True)
class Ok:
    """Aceptado: el candidato pasa a ser el estado vigente."""

    estado: State

    def __post_init__(self) -> None:
        if not isinstance(self.estado, State):
            raise ValueError("OK:estado")


@dataclass(frozen=True)
class Err:
    """Rechazado: el candidato NO entra, y se sabe por que."""

    violacion: GuardViolation

    def __post_init__(self) -> None:
        if not isinstance(self.violacion, GuardViolation):
            raise ValueError("ERR:violacion")


Result = Union[Ok, Err]


def es_ok(r: Result) -> bool:
    return isinstance(r, Ok)


def es_err(r: Result) -> bool:
    return isinstance(r, Err)


def causa_de(r: Result) -> str:
    """Causa del rechazo, o "" si pasa. Un solo lector de causa para todo."""
    return "" if isinstance(r, Ok) else r.violacion.causa


def estado_de(r: Result) -> Optional[State]:
    return r.estado if isinstance(r, Ok) else None


def violacion_de(r: Result) -> Optional[GuardViolation]:
    return None if isinstance(r, Ok) else r.violacion

# --------------------------------------------------------------------- TOL
# Capa de TOLERANCIA DERIVADA: platino_core/guards.py consume platino_core/bounds.py.
#
# Anti-fusion POR CONSTRUCCION: se importa el MODULO, nunca los simbolos que
# colisionan. `bounds` expone sus propios `Ok`/`Err`/`Result` y DOS
# `bits_garantizados` (funcion de modulo y propiedad de FormaAfin); importando el
# modulo el sombreado es IMPOSIBLE, en vez de improbable.
#
# La tolerancia NO se escribe: se MIDE con el analizador ya verificado. Prohibido
# reimplementar `nextafter`, re-derivar `u_mach` o recontar bits: seria un segundo
# metro para el mismo objeto. Un `Tolerancia` acunado contra otro universo
# (base != U_MACH) NO es comparable y se rechaza.
#
# Tres estados, nunca dos: EXACTA (`tol == 0.0`: exactitud CERTIFICADA por radio
# nulo), ACOTADA (`tol > 0.0` con `bits >= 1`) y SIN_COTA (no hay Tolerancia ->
# rechazo). Un cero NO es "no medido": es el analizador diciendo que no introdujo
# residuo.


class _CausaTipada(Exception):
    """Canal de causa EXACTA para los predicados de tolerancia.

    `Regla.evaluar` traduce esta excepcion a `Err` con la causa que trae. Es un
    canal de causa, NO una segunda puerta de admision: la decision la sigue
    tomando el unico camino `Regla.evaluar`, y un predicado que no la lance sigue
    cayendo en `<nombre>:EXC`.
    """

    def __init__(self, causa: str) -> None:
        super().__init__(causa)
        self.causa = causa


def universo_declarado() -> str:
    """La linea UNIVERSO DECLARADO del analizador. Viaja con cada Tolerancia."""
    return _bd.universo_por_defecto().linea()


@dataclass(frozen=True)
class Tolerancia:
    """Semi-ancho ABSOLUTO admitido, DERIVADO de platino_core.bounds — nunca elegido.

    tol     : semi-ancho >= 0. `0.0` = exactitud certificada (radio nulo), no
              "sin medir".
    bits    : bits significativos garantizados por el analizador, en
              [0, PRECISION_BITS].
    escala  : magnitud de referencia sobre la que se midio tol.
    base    : u_mach del universo declarado; DEBE coincidir con bounds.U_MACH.
    exacta  : debe COINCIDIR con (tol == 0.0): un rotulo que la linea siguiente
              desmiente no protege, informa.
    firma   : identidad textual reproducible (delegada o compuesta con prefijo).
    universo: la linea UNIVERSO DECLARADO de la que salio la medida.
    """

    tol: float
    bits: int
    escala: float
    base: float
    exacta: bool
    firma: str
    universo: str

    def __post_init__(self) -> None:
        # 1) los tres reales: crudo o no finito -> misma causa (fail-closed)
        for v in (self.tol, self.escala, self.base):
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ValueError("TOL:NO_FINITA")
            if not math.isfinite(v):
                raise ValueError("TOL:NO_FINITA")
        # 2) signo: una magnitud negativa no es una cota
        if self.tol < 0.0 or self.escala < 0.0:
            raise ValueError("TOL:NEGATIVA")
        # 3) bits dentro de la ventana declarada
        if isinstance(self.bits, bool) or not isinstance(self.bits, int):
            raise ValueError("TOL:BITS_FUERA_DE_RANGO")
        if self.bits < 0 or self.bits > _bd.PRECISION_BITS:
            raise ValueError("TOL:BITS_FUERA_DE_RANGO")
        # 4) universo ajeno: acunada contra OTRO u_mach -> no comparable
        if self.base != _bd.U_MACH:
            raise ValueError("TOL:UNIVERSO_AJENO")
        # 5) rotulo que miente (declarar exacta una TOL no nula, o al reves)
        if not isinstance(self.exacta, bool) or self.exacta != (self.tol == 0.0):
            raise ValueError("TOL:ROTULO_MIENTE")
        # 6) la identidad no puede venir vacia
        if not isinstance(self.firma, str) or not self.firma:
            raise ValueError("TOL:FIRMA")
        if not isinstance(self.universo, str) or not self.universo:
            raise ValueError("TOL:UNIVERSO")

    # -- constructores: la tolerancia no se escribe, se mide -----------------
    @classmethod
    def de_forma(cls, fa: "_bd.FormaAfin", *, escala: Optional[float] = None) -> "Tolerancia":
        """TOL de una forma afin. `radio() == 0.0` -> `tol == 0.0` (caso entero).

        La forma relativa `escala · 2**-bits` se imprime JUNTO a la absoluta usada:
        son un PAR impreso, no una eleccion posterior a la salida.
        """
        if not isinstance(fa, _bd.FormaAfin):
            raise ValueError("TOL:FORMA_CRUDA")
        rad = fa.radio()                       # una sola lectura
        bits = fa.bits_garantizados()
        esc = abs(fa.c) if escala is None else float(escala)
        tol = _bd.magnitud_sup(rad)            # cota dura YA probada, no re-derivada
        rel = _bd.magnitud_sup(esc * (2.0 ** -bits))
        firma = ("AFIN bits>={} radio={:.17g} c={:.17g} escala={:.17g} "
                 "usada_absoluta={:.17g} derivada_relativa={:.17g} u={:.17g} "
                 "motor={}").format(bits, rad, fa.c, esc, tol, rel,
                                    _bd.U_MACH, _bd.MOTOR)
        return cls(tol=tol, bits=bits, escala=esc, base=_bd.U_MACH,
                   exacta=(tol == 0.0), firma=firma, universo=universo_declarado())

    @classmethod
    def de_cota(cls, cota: "_bd.CotaFlotante", *,
                escala: Optional[float] = None) -> "Tolerancia":
        """TOL de una `CotaFlotante`. La firma se DELEGA verbatim: no se recompone.

        `escala` por defecto ES `tol`: aqui la referencia y la cota son el mismo
        objeto, y se declara en vez de esconderse.
        """
        if not isinstance(cota, _bd.CotaFlotante):
            raise ValueError("TOL:COTA_CRUDA")
        tol = _bd.magnitud_sup(cota.cota_afina)
        esc = tol if escala is None else float(escala)
        return cls(tol=tol, bits=cota.bits_garantizados_min, escala=esc,
                   base=cota.u_mach, exacta=(tol == 0.0), firma=cota.firma(),
                   universo=universo_declarado())

    @classmethod
    def de_entero(cls, n: int) -> "Tolerancia":
        """El caso entero certificado: puerta que PUEDE fallar.

        Fuera de ventana no devuelve una TOL floja: FALLA
        (`TOL:ENTERO_FUERA_DE_VENTANA`), porque ahi ya no hay exactitud que
        certificar.
        """
        if isinstance(n, bool) or not isinstance(n, int):
            raise ValueError("TOL:ENTERO_FUERA_DE_VENTANA")
        if abs(n) > 2 ** _bd.PRECISION_BITS or float(n) != n:
            raise ValueError("TOL:ENTERO_FUERA_DE_VENTANA")
        firma = "ENTERO n={} ventana={} exacta=True u={:.17g} motor={}".format(
            n, 2 ** _bd.PRECISION_BITS, _bd.U_MACH, _bd.MOTOR)
        return cls(tol=0.0, bits=_bd.PRECISION_BITS, escala=abs(float(n)),
                   base=_bd.U_MACH, exacta=True, firma=firma,
                   universo=universo_declarado())


def tol_de_forma(fa: "_bd.FormaAfin", *, escala: Optional[float] = None) -> Tolerancia:
    return Tolerancia.de_forma(fa, escala=escala)


def tol_de_cota(cota: "_bd.CotaFlotante", *, escala: Optional[float] = None) -> Tolerancia:
    return Tolerancia.de_cota(cota, escala=escala)


def tol_de_entero(n: int) -> Tolerancia:
    return Tolerancia.de_entero(n)

# ---------------------------------------------------------------- peticion
@dataclass(frozen=True)
class Peticion:
    """Lo unico que una guarda puede leer: el texto propuesto, el candidato ya
    construido, el estado previo (si la guarda lo necesita) y la clase de la
    muestra. Nada mas: si una regla necesita algo que no esta aqui, su lugar es
    el constructor de la transicion, no una guarda.

    Extension ADITIVA: si el predicado es NUMERICO, `tol` aporta la Tolerancia
    medida contra la que compara. `None` significa RECHAZO con causa, jamas un
    epsilon por defecto.
    """

    texto: str
    cand: State
    prev: Optional[State] = None
    clase: str = ""
    tol: Optional["Tolerancia"] = None

    def __post_init__(self) -> None:
        if not isinstance(self.texto, str):
            raise ValueError("PET:texto")
        if not isinstance(self.cand, State):
            raise ValueError("PET:cand")
        if self.prev is not None and not isinstance(self.prev, State):
            raise ValueError("PET:prev")
        if not isinstance(self.clase, str):
            raise ValueError("PET:clase")
        if self.tol is not None and not isinstance(self.tol, Tolerancia):
            raise ValueError("PET:tol")


@runtime_checkable
class Guard(Protocol):
    """Contrato minimo de una guarda. Duck-typed a proposito: el motor solo
    pide `nombre` y `evaluar`, de modo que una guarda del caso de uso pueda
    venir de cualquier familia."""

    nombre: str

    def evaluar(self, p: Peticion) -> Result:  # pragma: no cover - contrato
        ...


# ------------------------------------------------------------------- reglas
@dataclass(frozen=True)
class Regla:
    """Una guarda atomica declarativa: nombre + clase + predicado puro.

    El predicado recibe la Peticion y debe devolver True por identidad.
    Cualquier excepcion se convierte en rechazo con causa "<nombre>:EXC":
    fail-closed sin perder la causa.
    """

    nombre: str
    kind: GuardKind
    predicado: Callable[[Peticion], bool]
    es_forma: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.nombre, str) or not self.nombre:
            raise ValueError("RG:nombre")
        if not isinstance(self.kind, GuardKind):
            raise ValueError("RG:kind")
        if not callable(self.predicado):
            raise ValueError("RG:predicado")
        if not isinstance(self.es_forma, bool):
            raise ValueError("RG:es_forma")

    def evaluar(self, p: Peticion) -> Result:
        try:
            verde = self.predicado(p)
        except _CausaTipada as exc:  # canal de causa exacta (no seg. puerta)
            return Err(GuardViolation(exc.causa, self.kind, self.es_forma))
        except Exception:  # noqa: BLE001 - fail-closed declarado
            return Err(GuardViolation(f"{self.nombre}:EXC", self.kind, self.es_forma))
        if verde is True:
            return Ok(p.cand)
        return Err(GuardViolation(self.nombre, self.kind, self.es_forma))


# ----------------------------------------------------- reglas de tolerancia
# Acunan `Regla` ORDINARIAS: el motor no se bifurca. La TOL entra por el DATO
# (`Peticion.tol`), no por una rama nueva de evaluacion. El accesor lo aporta el
# llamador (`Callable[[State], float]`) porque `State` no es numerico por
# construccion y es un vecino en movimiento: la capa de tolerancias no se acopla
# a su forma.


def regla_cerca_de(nombre: str, valor: Callable[[State], float], *,
                   relativa: bool = False) -> Regla:
    """Admite si `|a - b| <= tol` (o `<= tol·max(|a|,|b|)` si `relativa`).

    `a` y `b` se leen del candidato y del previo por el mismo accesor: la regla
    es RELATIONAL por necesidad, no por conveniencia.

    Fail-closed con causa distinguible: sin Tolerancia -> `SIN_COTA`; sin digitos
    utiles -> `SIN_DIGITOS`; no finito -> `NO_COMPARABLE`; fuera de cota ->
    `TOL_EXCEDIDA`, y esa causa LLEVA LA FIRMA (la tolerancia no es un numero
    suelto: es el numero + su derivacion).
    """
    if not isinstance(nombre, str) or not nombre:
        raise ValueError("RG:nombre")
    if not callable(valor):
        raise ValueError("RG:valor")

    def _pred(p: Peticion) -> bool:
        t = p.tol
        if t is None:
            raise _CausaTipada(nombre + ":SIN_COTA")
        if t.bits == 0:
            raise _CausaTipada(nombre + ":SIN_DIGITOS")
        a = float(valor(p.cand))
        b = float(valor(p.prev)) if p.prev is not None else a
        if not (math.isfinite(a) and math.isfinite(b)):
            raise _CausaTipada(nombre + ":NO_COMPARABLE")
        umbral = t.tol * max(abs(a), abs(b)) if relativa else t.tol
        if abs(a - b) <= umbral:
            return True
        raise _CausaTipada("{}:TOL_EXCEDIDA firma[{}]".format(nombre, t.firma))

    return Regla(nombre, GuardKind.RELATIONAL, _pred)


def regla_exacta(nombre: str, valor: Callable[[State], float]) -> Regla:
    """Admite SOLO identidad estricta, y solo si la Tolerancia es EXACTA.

    Una TOL no exacta no autoriza a comparar por identidad: se rechaza con
    `TOL_NO_EXACTA` en vez de estrechar el predicado en silencio.
    """
    if not isinstance(nombre, str) or not nombre:
        raise ValueError("RG:nombre")
    if not callable(valor):
        raise ValueError("RG:valor")

    def _pred(p: Peticion) -> bool:
        t = p.tol
        if t is None:
            raise _CausaTipada(nombre + ":SIN_COTA")
        if not t.exacta:
            raise _CausaTipada(nombre + ":TOL_NO_EXACTA")
        a = float(valor(p.cand))
        b = float(valor(p.prev)) if p.prev is not None else a
        if not (math.isfinite(a) and math.isfinite(b)):
            raise _CausaTipada(nombre + ":NO_COMPARABLE")
        if a == b:
            return True
        raise _CausaTipada("{}:NO_EXACTO firma[{}]".format(nombre, t.firma))

    return Regla(nombre, GuardKind.RELATIONAL, _pred)


@dataclass(frozen=True)
class CompositeGuard:
    """Composicion ORDENADA de guardas. Reporta la PRIMERA violacion.

    El orden de `reglas` es parte del objeto (no se reordena al vuelo): con dos
    reglas que rechazan, el orden decide QUE causa se reporta. La clase del
    compuesto se declara por agregacion: RELATIONAL si algun miembro lo es.

    `vacia()` existe para que el brazo sin guarda de invariante NO sea un caso
    especial del motor: es un compuesto con cero reglas.
    """

    reglas: tuple = ()
    nombre: str = "G"
    es_naive: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.nombre, str) or not self.nombre:
            raise ValueError("CG:nombre")
        if not isinstance(self.reglas, tuple):
            raise ValueError("CG:reglas")
        for r in self.reglas:
            if not callable(getattr(r, "evaluar", None)):
                raise ValueError("CG:regla_sin_evaluar")
        if not isinstance(self.es_naive, bool):
            raise ValueError("CG:es_naive")

    @classmethod
    def vacia(cls, nombre: str = "G_naive") -> "CompositeGuard":
        """Compuesto sin reglas: admite todo. Es el estado de guarda del
        esquema puro (no hay invariante que guardar)."""
        return cls((), nombre, True)

    @property
    def kind(self) -> GuardKind:
        for r in self.reglas:
            if getattr(r, "kind", GuardKind.LOCAL) is GuardKind.RELATIONAL:
                return GuardKind.RELATIONAL
        return GuardKind.LOCAL

    def __len__(self) -> int:
        return len(self.reglas)

    def evaluar(self, p: Peticion) -> Result:
        for r in self.reglas:
            res = r.evaluar(p)
            if isinstance(res, Err):
                return res
        return Ok(p.cand)


# --------------------------------------------------------------- self-test
def _self_test() -> int:
    fallos: list[str] = []
    total = [0]

    def chk(nombre: str, cond: bool) -> None:
        total[0] += 1
        print(("[ok]   " if cond else "[ROJO] ") + nombre)
        if not cond:
            fallos.append(nombre)

    from dataclasses import dataclass as _dc

    from platino_core.types import Payload, Provenance

    @_dc(frozen=True)
    class _Carga(Payload):
        n: int

        def campos(self):
            return (("n", self.n),)

    def _st(idn: int, n: int):
        return State(Provenance("T0" if idn == 0 else "T1", idn, -1 if idn == 0 else 0), _Carga(n))

    print(f"== self-test {HUELLA} · {VERSION} ==")
    print(f"-- capa TOL: {HUELLA_TOL}")
    print(universo_declarado())

    prev, cand = _st(0, 0), _st(1, 1)
    pet = Peticion(texto="{}", cand=cand, prev=prev, clase="NORM")

    # -- regla atomica: paso por identidad, rechazo con causa
    r_local = Regla("DOM:NO_NEGATIVO", GuardKind.LOCAL, lambda p: p.cand.payload.n >= 0)
    r_rel = Regla("APL:PASO", GuardKind.RELATIONAL,
                  lambda p: p.prev is None or p.cand.payload.n == p.prev.payload.n + 1)
    chk("regla local admite", es_ok(r_local.evaluar(pet)))
    chk("regla relacional admite", es_ok(r_rel.evaluar(pet)))
    pet_malo = Peticion(texto="{}", cand=_st(1, 5), prev=prev)
    r5 = r_rel.evaluar(pet_malo)
    chk("regla relacional rechaza con su nombre de causa", causa_de(r5) == "APL:PASO")
    chk("el rechazo declara su clase", violacion_de(r5).kind is GuardKind.RELATIONAL)
    chk("el rechazo declara que no es de forma", violacion_de(r5).es_forma is False)

    # -- fail-closed: excepcion != invariante (dos causas distintas)
    r_exc = Regla("DOM:EXPLOTA", GuardKind.LOCAL, lambda p: 1 / 0)
    chk("predicado que lanza -> causa :EXC", causa_de(r_exc.evaluar(pet)) == "DOM:EXPLOTA:EXC")
    r_no_bool = Regla("DOM:VERAZ", GuardKind.LOCAL, lambda p: 1)
    chk("predicado veraz que no es True -> rechaza",
        causa_de(r_no_bool.evaluar(pet)) == "DOM:VERAZ")
    chk("el veraz-no-True NO se confunde con excepcion",
        causa_de(r_no_bool.evaluar(pet)) != "DOM:VERAZ:EXC")

    # -- predicado puro: no toca el estado (inmutabilidad)
    antes = pet.cand.digest()
    _ = r_local.evaluar(pet)
    chk("la guarda no muta el candidato", pet.cand.digest() == antes)

    # -- composicion: el ORDEN decide la causa reportada (control con dos rojos)
    ra = Regla("A", GuardKind.LOCAL, lambda p: False)
    rb = Regla("B", GuardKind.RELATIONAL, lambda p: False)
    cg_ab = CompositeGuard((ra, rb), "G_ab")
    cg_ba = CompositeGuard((rb, ra), "G_ba")
    chk("compuesto (A,B) reporta A", causa_de(cg_ab.evaluar(pet)) == "A")
    chk("compuesto (B,A) reporta B", causa_de(cg_ba.evaluar(pet)) == "B")
    chk("la causa reportada cambia con el orden (no es adorno)",
        causa_de(cg_ab.evaluar(pet)) != causa_de(cg_ba.evaluar(pet)))
    chk("compuesto con un relacional declara RELATIONAL",
        cg_ab.kind is GuardKind.RELATIONAL)
    chk("compuesto solo-local declara LOCAL",
        CompositeGuard((ra,), "G_a").kind is GuardKind.LOCAL)

    # -- compuesto vacio: admite todo (el brazo sin guarda no es caso especial)
    vacia = CompositeGuard.vacia()
    chk("compuesto vacio admite", es_ok(vacia.evaluar(pet)))
    chk("compuesto vacio declara es_naive", vacia.es_naive is True)
    chk("compuesto vacio tiene 0 reglas", len(vacia) == 0)
    chk("compuesto vacio declara LOCAL (nada que agregar)",
        vacia.kind is GuardKind.LOCAL)
    chk("el nombre del compuesto vacio viaja", vacia.nombre == "G_naive")

    # -- el pase devuelve el candidato, no una copia ni el previo
    chk("el pase devuelve el mismo candidato",
        CompositeGuard((r_local,), "G").evaluar(pet).estado is pet.cand)

    # -- validaciones del contrato
    def lanza(nombre: str, fn, causa: str) -> None:
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            chk(f"{nombre} -> {causa}", causa in str(e))
            return
        chk(f"{nombre} -> {causa}", False)

    lanza("violacion sin causa", lambda: GuardViolation(""), "GV:causa")
    lanza("violacion con kind crudo", lambda: GuardViolation("X", "LOCAL"), "GV:kind")
    lanza("Ok sin estado", lambda: Ok(7), "OK:estado")
    lanza("Err sin violacion", lambda: Err("X"), "ERR:violacion")
    lanza("peticion sin texto-str", lambda: Peticion(7, cand), "PET:texto")
    lanza("peticion sin candidato", lambda: Peticion("{}", 7), "PET:cand")
    lanza("peticion con prev crudo", lambda: Peticion("{}", cand, 7), "PET:prev")
    lanza("regla sin nombre", lambda: Regla("", GuardKind.LOCAL, lambda p: True), "RG:nombre")
    lanza("regla con predicado crudo",
          lambda: Regla("X", GuardKind.LOCAL, 7), "RG:predicado")
    lanza("compuesto con regla sin evaluar",
          lambda: CompositeGuard((7,)), "CG:regla_sin_evaluar")

    # -- C1..C8: la capa TOL viene de platino_core.bounds (medida, no elegida) -----
    def _lanza_causa(fn, causa: str) -> bool:
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            return causa in str(e)
        return False

    t7 = tol_de_entero(7)
    chk("C1 tol_de_entero(7) EXACTA con la mantisa completa",
        t7.tol == 0.0 and t7.exacta is True and t7.bits == _bd.PRECISION_BITS)

    chk("C2 la ventana admite 2**53 y rechaza 2**53+1 con su causa",
        tol_de_entero(2 ** 53).exacta is True
        and _lanza_causa(lambda: tol_de_entero(2 ** 53 + 1),
                         "TOL:ENTERO_FUERA_DE_VENTANA"))

    chk("C3 forma constante: TOL == 0 y el metro CONSERVA el cero",
        tol_de_forma(_bd.FormaAfin.constante(3.0)).tol == 0.0
        and _bd.magnitud_sup(0.0) == 0.0
        and _bd.magnitud_sup(0.0) != 5e-324)

    t_cero = tol_de_forma(_bd.FormaAfin(1.0, 0.0, 0.0))
    t_res = tol_de_forma(_bd.FormaAfin(1.0, 1e-3, 0.0))
    chk("C4 la TOL se mueve con el objeto: dos firmas, dos veredictos",
        t_cero.firma != t_res.firma and t_cero.exacta is True
        and t_res.exacta is False and t_res.tol > 0.0)

    r_cerca = regla_cerca_de("NUM:CERCA", lambda s: float(s.payload.n))
    chk("C5 sin Tolerancia NO hay epsilon por defecto",
        causa_de(r_cerca.evaluar(pet)) == "NUM:CERCA:SIN_COTA")

    chk("C6 guards.Ok y bounds.Ok son objetos distintos (no fusion)",
        Ok is not _bd.Ok)

    cota_demo = _bd.CotaFlotante(n_pasos=8, u_mach=_bd.U_MACH,
                                 cota_afina=3.880511e-11,
                                 tasa_crecimiento="LINEAL",
                                 bits_garantizados_min=43)
    chk("C7 la firma de la cota se delega verbatim",
        tol_de_cota(cota_demo).firma == cota_demo.firma())

    chk("C8 una base de otro universo se rechaza (no comparable)",
        _lanza_causa(
            lambda: Tolerancia(tol=0.0, bits=53, escala=1.0, base=2.0 ** -24,
                               exacta=True, firma="AJENA", universo="AJENO"),
            "TOL:UNIVERSO_AJENO"))

    print(f"CONTROLES={total[0]} OK={total[0] - len(fallos)}")
    print(f"-- fallos: {len(fallos)}")
    if fallos:
        for f in fallos:
            print("   ROJO:", f)
        return 2
    print("VEREDICTO: VERDE · la admision tipada se sostiene")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(_self_test())
