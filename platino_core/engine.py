#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""platino_core.engine — Maquina de estados funcional: transiciones, repliegues
acotados y telemetria de CUATRO metricas canonicas.

HUELLA-CORE-ENGINE-WORKLIST-DAG-20261013
VERSION: core-v1-20261013 · EMISION INMUTABLE.

REPARACION D4 (20261013): `telemetria()` calculaba `reint_total` (suma de
reintentos sobre TODAS las corridas) y lo descartaba: `R_bar` viajaba con su
DENOMINADOR declarado y SIN su numerador, asi que la tasa no era auditable
desde el objeto (el self-test murio en S1 con AttributeError sobre
`t1.reintentos`). Se expone `N_reintentos` como contador hermano de los demas
N_* y S1 declara los TRES terminos (numerador + tasa + denominador). Ninguna
canonica, ningun denominador ni `fila()` cambian de valor: solo viaja el
numerador que ya se calculaba. El rotulo del veredicto deja de afirmar un
numero fijo — imprime el conteo de comprobaciones efectivamente corridas.

REPARACION D5 (20261013): `Engine.__init__` calculaba `sumideros` recorriendo
las CLAVES de `transiciones` y quedandose con las que NO aparecen como destino
-> medía los nodos que nadie apunta (fuentes inalcanzables), no los que no
salen a ningun lado. El sumidero es del lado del DESTINO: `destinos - claves`.
Con `TRANS = {T0->T1, T1->T2, T2->T3}` la formula vieja daba `(T0, T1, T2)`
y la correcta da `(T3,)` (S10 enrojecio por causa propia: el rotulo decia
sumidero y el conteo medía otra cosa). No cambia ninguna otra lectura.

GENERALIZACION D6 (20261013) · EL MOTOR PASA DE CADENA A GRAFO. El avance deja
de ser `while cur.kind in transiciones` y pasa a ser una AGENDA determinista:
frente de tareas con orden lexicografico estricto `(id_nodo, kind)`, y un
transporte de recursos Gamma (Marcado) que se consume y se produce de forma PURA
y FAIL-CLOSED (precondicion del join -> guarda del paso -> postcondicion del
nodo). La CADENA LINEAL ES EL CASO DEGENERADO: `Transicion` se normaliza a
`TransicionDAG(origen=k, destinos=(Rama(d),), insumos_exigidos=(), salidas=())`
y con UNA arista por nodo la agenda reproduce la lista enlazada original, de
modo que los controles previos quedan intactos POR CONSTRUCCION, no por
tolerancia. El motor NO ramifica por brazo: A/B/C siguen siendo DATOS.

DECLARACION DECLARADA, NO SILENCIADA (el hueco del multi-destino). La tupla
A2.1 fija `Rama(destino, condicion)` y UN `construir` a nivel de TransicionDAG.
Con un constructor unico y DOS destinos, un nodo NO puede materializar dos
estados sucesores de distinta clase: un fork real exige que la ARISTA traiga su
propio constructor. Se anade `Rama.construir` OPCIONAL: `None` hereda el de la
TransicionDAG (por eso la normalizacion de G7 sigue siendo exacta y el caso
secuencial no cambia ni un digito); no nulo, es el constructor de la arista. Es
ADICION, no parche, y se declara en vez de silenciarse.

REPARACIONES D4/D5 (20261013) · se conservan integras: el numerador `N_reintentos`
sigue viajando junto a su tasa y su denominador, y `sumideros` sigue midiendo el
lado del DESTINO (`destinos - claves`), ahora sobre la union de las aristas
normalizadas (G7).

UNIVERSO DECLARADO: el motor de flujo (transiciones, repliegue, telemetria,
asercion fail-closed, contrato de salida). CERO lineas del caso de uso.

Traza con el testigo v3 (equivalencia declarada, no parafraseada):
  Transicion.construir  ==  _materializar(prev, texto, estricto=False)  (esquema)
  CompositeGuard        ==  la guarda de invariante (vacia en los brazos de control)
  Policy.presupuesto    ==  range((0 si A else max_reintentos) + 1)     (ratificado)
  Registro              ==  el dict por corrida de correr_brazo()
  Telemetria            ==  metricas(brazo), denominadores incluidos
  auditor               ==  auditoria_invariantes() -> viol_inv / det_inv
  oraculo               ==  oraculo()              -> ok_oraculo / causa_oraculo
  asercion_fail_closed  ==  la asercion D3, ACOTADA al universo del brazo
  contrato_rc           ==  los return 3 / 4 / 0 del cierre de v3

EL MOTOR NO RAMIFICA POR BRAZO. Los tres brazos de la medicion apareada salen
de DATOS, no de codigo:
  brazo A (sin guarda)   ->  Policy(max_reintentos=0) + CompositeGuard.vacia()
  brazo B (guarda laxa)  ->  Policy(k)                + CompositeGuard.vacia()
  brazo C (guarda plena) ->  Policy(k)                + CompositeGuard(reglas)
Asi la diferencia entre brazos mide el objeto (guarda y repliegue) y no una
bifurcacion del instrumento.

DOCTRINA VIVA DEL CONTEO (un conteo necesita TRES declarados): toda metrica
viaja con DENOMINADOR declarado, UNIVERSO declarado y MOTOR declarado. Si el
denominador es 0 la metrica vale None y se declara sin objeto: jamas se imprime
un 0 que solo cuadra consigo mismo.
"""

from __future__ import annotations

import json
import pathlib
import re
from dataclasses import dataclass, field
from typing import Any, Callable, ClassVar, Optional, Tuple, Union

if __package__ in (None, ""):  # ejecucion directa (self-test)
    import sys as _sys

    _sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from platino_core.guards import (  # noqa: E402
    CompositeGuard,
    Err,
    GuardKind,
    GuardViolation,
    Ok,
    Peticion,
    Result,
)
from platino_core.types import Context, Marcado, Payload, Provenance, State, _clase_de  # noqa: E402

HUELLA = "HUELLA-CORE-ENGINE-WORKLIST-DAG-20261013"
VERSION = "core-v1-20261013"

__all__ = [
    "HUELLA", "VERSION",
    "Constructor", "Veredicto", "Auditor", "Phi",
    "Transicion", "Rama", "TransicionDAG", "TareaPendiente",
    "Policy", "Registro", "ArmResult", "Telemetria",
    "Engine", "telemetria", "asercion_fail_closed", "contrato_rc",
    "gate_desacoplamiento",
]

Constructor = Callable[[Optional[State], Context, str], Result]
Veredicto = Callable[[tuple], tuple]
Auditor = Callable[[tuple], tuple]
Phi = Callable[[Optional[State], Context], str]


# -------------------------------------------------------------- transicion
@dataclass(frozen=True)
class Transicion:
    """Una arista del digrafo de estados.

    destino   : `kind` del nodo que produce (la CLAVE de la tabla siguiente)
    construir : esquema -> estado. Recibe (prev, ctx, texto) y devuelve Result.
    descripcion: para el registro humano. No se lee en tiempo de ejecucion.
    """

    destino: str
    construir: Constructor
    descripcion: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.destino, str) or not self.destino:
            raise ValueError("TR:destino")
        if not callable(self.construir):
            raise ValueError("TR:construir")
        if not isinstance(self.descripcion, str):
            raise ValueError("TR:descripcion")


# ------------------------------------------------------- grafo (worklist DAG)
# La Transicion de arriba NO se toca (G7). El grafo se anade AL LADO y la
# normalizacion del motor convierte una en el otro sin perdida.
@dataclass(frozen=True)
class Rama:
    """Una arista de salida: un destino con su condicion y su constructor.

    destino   : el `kind` del nodo sucesor por ESTA arista.
    condicion : `None` = arista INCONDICIONAL. `str` = nombre de la clave que
                debe evaluar a verdadero en `candidato.payload.campos()` o en el
                Context. En la cadena secuencial y en el juguete, TODAS son
                `None`: la condicion es del objeto, no del motor.
    construir : `None` = hereda la de la TransicionDAG (arista simple: el caso
                degenerado que reproduce la cadena). Callable = constructor
                PROPIO de la arista. Es la ADICION declarada en la cabecera:
                sin ella un nodo con dos destinos no puede materializar dos
                estados sucesores de distinta clase (fork real).
    """

    destino: str
    condicion: Optional[str] = None
    construir: Optional[Constructor] = None

    def __post_init__(self) -> None:
        if not isinstance(self.destino, str) or not self.destino:
            raise ValueError("RAMA:destino")
        if self.condicion is not None and not isinstance(self.condicion, str):
            raise ValueError("RAMA:condicion")
        if self.construir is not None and not callable(self.construir):
            raise ValueError("RAMA:construir")


@dataclass(frozen=True)
class TransicionDAG:
    """Una regla de nodo: desde `origen`, que sucesores salen y a que precio.

    origen           : el `kind` del nodo que ESTA regla expande (la clave).
    destinos         : las aristas de salida. `len == 1` ES la cadena
                       secuencial anterior; `len == 0` ES un nodo terminal que
                       solo CIERRA recursos (el join del juguete).
    insumos_exigidos : variables que deben estar ARMADAS en Gamma antes de
                       expandir este nodo (precondicion del join).
    salidas          : variables que la expansion deja ARMADAS (postcondicion).
    construir        : constructor por defecto de las aristas que traen `None`.
    descripcion      : registro para el humano; no se lee en tiempo de corrida.
    """

    origen: str
    destinos: Tuple[Rama, ...] = ()
    insumos_exigidos: Tuple[str, ...] = ()
    salidas: Tuple[str, ...] = ()
    construir: Optional[Constructor] = None
    descripcion: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.origen, str) or not self.origen:
            raise ValueError("TRD:origen")
        if not isinstance(self.destinos, tuple):
            raise ValueError("TRD:destinos")
        for r in self.destinos:
            if not isinstance(r, Rama):
                raise ValueError("TRD:rama")
        if self.construir is not None and not callable(self.construir):
            raise ValueError("TRD:construir")
        if self.destinos and self.construir is None and all(
            r.construir is None for r in self.destinos
        ):
            # Sin constructor no hay sucesor: es programacion, no objeto.
            # Fail-closed al CONSTRUIR el grafo, no al correrlo.
            raise ValueError("TRD:construir")
        for campo, nombre in ((self.insumos_exigidos, "TRD:insumos"),
                              (self.salidas, "TRD:salidas")):
            if not isinstance(campo, tuple) or any(
                (not isinstance(v, str) or not v) for v in campo
            ):
                raise ValueError(nombre)
        if not isinstance(self.descripcion, str):
            raise ValueError("TRD:descripcion")


@dataclass(frozen=True)
class TareaPendiente:
    """Un nodo por expandir. El orden lo fija `(id_nodo, kind)`.

    id_nodo       : contador monotonico del motor (0 = la raiz), asignado al
                    descubrir cada nodo. Ordena FIFO causalmente; `kind` es
                    el desempate lexicografico.
    kind          : el `kind` del nodo a expandir (clave en `transiciones`).
    estado_previo : el estado EN ese nodo (su `kind` coincide con `kind`).
    """

    id_nodo: int
    kind: str
    estado_previo: State

    def __post_init__(self) -> None:
        if isinstance(self.id_nodo, bool) or not isinstance(self.id_nodo, int):
            raise ValueError("TAREA:id_nodo")
        if self.id_nodo < 0:
            raise ValueError("TAREA:id_nodo")
        if not isinstance(self.kind, str) or not self.kind:
            raise ValueError("TAREA:kind")
        if not isinstance(self.estado_previo, State):
            raise ValueError("TAREA:estado_previo")


@dataclass(frozen=True)
class Policy:
    """Presupuesto de repliegue por paso.

    PRESUPUESTO = max_reintentos + 1 INTENTOS (ratificado). El +1 no es un
    descuento: el primer intento no es un reintento. Con max_reintentos = 0 el
    paso tiene un unico intento y el primer rechazo aborta la corrida.
    """

    max_reintentos: int = 0

    def __post_init__(self) -> None:
        if isinstance(self.max_reintentos, bool) or not isinstance(self.max_reintentos, int):
            raise ValueError("POL:max_reintentos")
        if self.max_reintentos < 0:
            raise ValueError("POL:max_reintentos")

    @property
    def presupuesto(self) -> int:
        return self.max_reintentos + 1


# ----------------------------------------------------------------- registro
@dataclass(frozen=True)
class Registro:
    """Resultado de UNA corrida. Espeja, campo a campo, el registro de v3."""

    completado: bool
    aceptado_1er: bool
    ok_oraculo: bool
    causa_oraculo: str
    causa_aborto: str
    reintentos: int
    presentados: int
    admitidos: int
    rechazados: int
    rechazos_forma: int
    rechazos_norm: int
    admitidos_basura: int
    viol_inv: int
    det_inv: tuple
    trayectoria: tuple

    @property
    def corrupta(self) -> bool:
        """Termino y el oraculo la declaro divergente (denominador de C_s)."""
        return bool(self.completado and not self.ok_oraculo)


@dataclass(frozen=True)
class ArmResult:
    """Telemetria cruda de un brazo: identidad + registros. Sin metricas."""

    arm: str
    guarda: str
    policy: Policy
    registros: tuple

    @property
    def n(self) -> int:
        return len(self.registros)


# --------------------------------------------------------------- telemetria
@dataclass(frozen=True)
class Telemetria:
    """Metricas de un brazo con sus denominadores DECLARADOS.

    CANONICAS (las cuatro de la medicion apareada, no negociables):
        C_s   tasa de corrupcion silenciosa entre las TERMINADAS
        T_f   tasa de terminacion sobre el presupuesto de pasos
        R_bar reintentos por corrida terminada
        FP_G  falsos positivos de la guarda (rechazo normativo sobre rechazos)
    AUXILIAR (declarada como tal, nunca se reporta sola):
        FN_G  basura admitida sobre admitidos

    Regla de reporte: C_s NUNCA viaja sola — viaja con su denominador, con
    T_f y con FP_G. Un brazo que termina todo y corrompe todo tiene C_s = 1.0
    con T_f = 1.0: el par es la medida, no el primero.
    """

    CANONICAS: ClassVar[tuple] = ("C_s", "T_f", "R_bar", "FP_G")

    arm: str
    guarda: str
    # -- contadores
    N_totales: int
    N_terminadas: int
    N_terminadas_corruptas: int
    N_reintentos: int
    N_presentados: int
    N_admitidos: int
    N_rechazados: int
    N_rechazos_forma: int
    N_rechazos_norm: int
    N_admitidos_basura: int
    N_viol_invariantes: int
    # -- canonicas (None si el denominador es 0)
    C_s: Optional[float]
    T_f: Optional[float]
    R_bar: Optional[float]
    FP_G: Optional[float]
    # -- auxiliar
    FN_G: Optional[float]
    # -- denominadores declarados
    denominador_C_s: int
    denominador_T_f: int
    denominador_R_bar: int
    denominador_FP_G: int
    denominador_FN_G: int
    # -- vista de primer intento (presupuesto pareado)
    N_prim_intento: int
    N_prim_corruptas: int
    T_f_1er: Optional[float]
    C_s_1er: Optional[float]
    denominador_C_s_1er: int

    def sin_objeto(self) -> tuple:
        """Canonicas cuyo denominador es 0: no hay objeto que medir.

        Se pregunta ANTES de cualquier identidad: un 0 sobre 0 no es un cero,
        es una ausencia declarada (la guarda de cero entradas va primero).
        """
        return tuple(n for n in self.CANONICAS if getattr(self, n) is None)

    def fila(self) -> str:
        def pc(x: Optional[float], d: int) -> str:
            return "N/A" if x is None else f"{100.0 * x:.4f}% [{d}]"

        def num(x: Optional[float], d: int) -> str:
            return "N/A" if x is None else f"{x:.4f} [{d}]"

        return (
            f"arm={self.arm} guarda={self.guarda} | "
            f"C_s={pc(self.C_s, self.denominador_C_s)} "
            f"T_f={pc(self.T_f, self.denominador_T_f)} "
            f"R_bar={num(self.R_bar, self.denominador_R_bar)} "
            f"reint_total={self.N_reintentos} "
            f"FP_G={pc(self.FP_G, self.denominador_FP_G)} | "
            f"aux FN_G={pc(self.FN_G, self.denominador_FN_G)} | "
            f"terminadas={self.N_terminadas}/{self.N_totales} "
            f"corruptas={self.N_terminadas_corruptas} "
            f"viol_inv={self.N_viol_invariantes} "
            f"1er_intento={self.N_prim_intento}"
        )


def telemetria(res: ArmResult) -> Telemetria:
    """Metricas de un ArmResult. Un solo definidor de cada denominador."""
    regs = res.registros
    n_tot = len(regs)
    n_ter = sum(1 for r in regs if r.completado)
    n_corr = sum(1 for r in regs if r.corrupta)
    reint_total = sum(r.reintentos for r in regs)  # sobre TODAS las corridas
    n_pres = sum(r.presentados for r in regs)
    n_adm = sum(r.admitidos for r in regs)
    n_rech = sum(r.rechazados for r in regs)
    n_forma = sum(r.rechazos_forma for r in regs)
    n_norm = sum(r.rechazos_norm for r in regs)
    n_basura = sum(r.admitidos_basura for r in regs)
    n_viol = sum(r.viol_inv for r in regs)

    prim = tuple(r for r in regs if r.aceptado_1er)
    n_prim = len(prim)
    n_prim_corr = sum(1 for r in prim if r.corrupta)

    return Telemetria(
        arm=res.arm,
        guarda=res.guarda,
        N_totales=n_tot,
        N_terminadas=n_ter,
        N_terminadas_corruptas=n_corr,
        N_reintentos=reint_total,
        N_presentados=n_pres,
        N_admitidos=n_adm,
        N_rechazados=n_rech,
        N_rechazos_forma=n_forma,
        N_rechazos_norm=n_norm,
        N_admitidos_basura=n_basura,
        N_viol_invariantes=n_viol,
        C_s=(n_corr / n_ter) if n_ter else None,
        T_f=(n_ter / n_tot) if n_tot else None,
        R_bar=(reint_total / n_ter) if n_ter else None,
        FP_G=(n_norm / n_rech) if n_rech else None,
        FN_G=(n_basura / n_adm) if n_adm else None,
        denominador_C_s=n_ter,
        denominador_T_f=n_tot,
        denominador_R_bar=n_ter,
        denominador_FP_G=n_rech,
        denominador_FN_G=n_adm,
        N_prim_intento=n_prim,
        N_prim_corruptas=n_prim_corr,
        T_f_1er=(n_prim / n_tot) if n_tot else None,
        C_s_1er=(n_prim_corr / n_prim) if n_prim else None,
        denominador_C_s_1er=n_prim,
    )


# ------------------------------------------------------------------- motor
class Engine:
    """El automata: recorre `transiciones` desde `estado0` con repliegue.

    No ramifica por brazo: el brazo (A/B/C) se expresa como datos
    (Policy + guarda), de modo que el instrumento sea el mismo en los tres.
    """

    def __init__(
        self,
        transiciones: dict,
        guarda: Any,
        oraculo: Veredicto,
        auditor: Auditor,
        policy: Optional[Policy] = None,
        arm: str = "C",
        etiqueta_norm: str = "NORM",
        etiquetas_basura: tuple = ("SEM", "COMP"),
        regimen: str = "LINEAL_ESTRICTO",
        recursos_admisibles: Tuple[str, ...] = (),
        gamma0: Optional[Marcado] = None,
    ) -> None:
        if not isinstance(transiciones, dict) or not transiciones:
            raise ValueError("ENG:transiciones")
        normal: dict = {}
        for k, v in transiciones.items():
            if not isinstance(k, str):
                raise ValueError("ENG:transicion_mal_formada")
            normal[k] = self._normalizar(k, v)
        self.transiciones = normal
        if not callable(getattr(guarda, "evaluar", None)):
            raise ValueError("ENG:guarda_sin_evaluar")
        self.guarda = guarda
        if not callable(oraculo):
            raise ValueError("ENG:oraculo")
        self.oraculo = oraculo
        if not callable(auditor):
            raise ValueError("ENG:auditor")
        self.auditor = auditor
        self.policy = policy if policy is not None else Policy(0)
        if not isinstance(self.policy, Policy):
            raise ValueError("ENG:policy")
        self.arm = arm
        self.etiqueta_norm = etiqueta_norm
        self.etiquetas_basura = tuple(etiquetas_basura)
        if regimen not in ("LINEAL_ESTRICTO", "AFIN"):
            raise ValueError("ENG:regimen")
        self.regimen = regimen
        if not isinstance(recursos_admisibles, tuple) or any(
            (not isinstance(v, str) or not v) for v in recursos_admisibles
        ):
            raise ValueError("ENG:recursos_admisibles")
        self.recursos_admisibles = tuple(recursos_admisibles)
        if gamma0 is not None and not isinstance(gamma0, Marcado):
            raise ValueError("ENG:gamma0")
        self.gamma0 = gamma0 if gamma0 is not None else Marcado(())
        del regimen, recursos_admisibles, gamma0  # ya consumidos arriba
        destinos = {r.destino for t in self.transiciones.values() for r in t.destinos}
        self.sumideros = tuple(sorted(destinos - set(self.transiciones)))

    # ------------------------------------------------------------ G7 · normal
    @staticmethod
    def _normalizar(clave: str, valor: Any) -> TransicionDAG:
        """G7 · la Transicion historica se normaliza a un DAG de UNA arista.

        `Transicion(destino=d, construir=c, descripcion=x)` ->
        `TransicionDAG(origen=clave, destinos=(Rama(d),), insumos=(), salidas=(),
        construir=c, descripcion=x)`. Con una sola arista el grafo ES la cadena:
        la retrocompatibilidad no se negocia, se construye.
        """
        if isinstance(valor, TransicionDAG):
            if valor.origen != clave:
                raise ValueError("ENG:origen_desalineado")
            return valor
        if isinstance(valor, Transicion):
            return TransicionDAG(
                origen=clave,
                destinos=(Rama(destino=valor.destino),),
                insumos_exigidos=(),
                salidas=(),
                construir=valor.construir,
                descripcion=valor.descripcion,
            )
        raise ValueError("ENG:transicion_mal_formada")

    # ------------------------------------------------------------------ run
    def run(self, estado0: State, phi: Phi, ctx: Context, n: int) -> ArmResult:
        """n corridas INDEPENDIENTES desde estado0. No acumula entre corridas:
        cada corrida arranca del mismo estado inicial (medicion apareada)."""
        if not isinstance(estado0, State):
            raise ValueError("ENG:estado0")
        if not callable(phi):
            raise ValueError("ENG:phi")
        if isinstance(n, bool) or not isinstance(n, int) or n < 0:
            raise ValueError("ENG:n")
        regs = tuple(self._corrida(estado0, phi, ctx) for _ in range(n))
        return ArmResult(self.arm, getattr(self.guarda, "nombre", "?"), self.policy, regs)

    # -------------------------------------------------------- agenda (D6)
    @staticmethod
    def _join_bloquea(tr: TransicionDAG, gamma: Marcado) -> bool:
        """Precondicion del join: un insumo NUNCA DECLARADO espera a su productor.

        `None` = la variable aun no se declaro -> la rama productora no corrio ->
        SE SUSPENDE y la agenda avanza por otro nodo. `0` = ya declarada y
        consumida -> NO se suspende: el nodo corre y el consumo fail-closed
        detona `LINEAL:DOBLE_CONSUMO` (una colision se MIDE, no se evita).
        `1` = lista. Es la asimetria que separa `BLOQUEO_MUTUO` de colision.
        """
        for vid in tr.insumos_exigidos:
            if gamma.estado_de(vid) is None:
                return True
        return False

    def _auditoria_terminal(self, gamma: Marcado) -> bool:
        """Cierre de la agenda sobre los recursos que quedaron ARMADOS.

        ESTRICTO: toda variable armada es una fuga -> Gamma debe quedar vacio.
        AFIN: se toleran las variables declaradas admisibles para el regimen.
        """
        if self.regimen == "AFIN":
            return all(vid in self.recursos_admisibles for vid in gamma.activos())
        return gamma.es_vacio()

    def _corrida(self, estado0: State, phi: Phi, ctx: Context) -> Registro:
        gamma = self.gamma0
        tray: list = [estado0]
        kinds_tray = {estado0.kind}
        reintentos = presentados = admitidos = rechazados = 0
        rech_forma = rech_norm = adm_basura = 0
        causa_aborto = ""
        abortado = False
        aceptado_1er = True

        # Agenda: frente de tareas; se elige la MENOR por (id_nodo, kind).
        frente: list = []
        en_frente: set = set()
        expandidos: set = set()
        sig_id = 1
        if estado0.kind in self.transiciones:
            frente.append(TareaPendiente(0, estado0.kind, estado0))
            en_frente.add(estado0.kind)

        while frente and not abortado:
            elegible: Optional[TareaPendiente] = None
            for t in frente:
                if self._join_bloquea(self.transiciones[t.kind], gamma):
                    continue
                # HUELLA-CORE-ENGINE-WORKLIST-DAG-20261013-R2
                if elegible is None or (t.id_nodo, t.kind) < (elegible.id_nodo,
                                                              elegible.kind):
                    elegible = t
            if elegible is None:
                # Hay nodos pendientes y NINGUNO puede avanzar: no es presupuesto
                # agotado, es un cuelgue de la agenda (G6).
                abortado = True
                causa_aborto = "CONTRATO:BLOQUEO_MUTUO"
                break
            frente.remove(elegible)
            en_frente.discard(elegible.kind)
            expandidos.add(elegible.kind)

            tr = self.transiciones[elegible.kind]
            prev = elegible.estado_previo

            # 1 · consumo de insumos: precondicion del join, SIN aplicacion
            #     parcial (si algo falta, Gamma no se toca).
            g_cons, err_cons = gamma.consume(tr.insumos_exigidos)
            if err_cons is not None:
                abortado = True
                causa_aborto = err_cons
                break

            # 2 · una expansion por arista (repliegue acotado -> candidato).
            sucesores: list = []
            for rama in tr.destinos:
                construir = rama.construir if rama.construir is not None else tr.construir
                aceptado = False
                for intento in range(self.policy.presupuesto):
                    texto = phi(prev, ctx)
                    if not isinstance(texto, str):
                        raise ValueError("CONTRATO:TEXTO")
                    presentados += 1
                    clase = _clase_de(ctx)

                    res = construir(prev, ctx, texto)
                    if isinstance(res, Err):
                        # Esquema: el brazo sin guarda comparte este MISMO camino.
                        rechazados += 1
                        rech_forma += 1
                        causa_aborto = res.violacion.causa
                        if intento > 0:
                            reintentos += 1
                            aceptado_1er = False
                        continue

                    cand = res.estado
                    if cand.kind != rama.destino:
                        # Error de programacion, no de objeto: se corta en seco.
                        raise ValueError(f"CONTRATO:DESTINO:{cand.kind}!={rama.destino}")

                    gres = self.guarda.evaluar(
                        Peticion(texto=texto, cand=cand, prev=prev, clase=clase)
                    )
                    if isinstance(gres, Err):
                        rechazados += 1
                        causa_aborto = gres.violacion.causa
                        if clase == self.etiqueta_norm:
                            rech_norm += 1
                        if intento > 0:
                            reintentos += 1
                            aceptado_1er = False
                        continue

                    admitidos += 1
                    if clase in self.etiquetas_basura:
                        adm_basura += 1
                    if intento > 0:
                        reintentos += 1
                        aceptado_1er = False
                    sucesores.append(cand)
                    aceptado = True
                    break

                if not aceptado:
                    abortado = True
                    break
            if abortado:
                break

            # 3 · activacion de salidas: postcondicion del nodo.
            g_prod, err_prod = g_cons.produce(tr.salidas)
            if err_prod is not None:
                abortado = True
                causa_aborto = err_prod
                break
            gamma = g_prod

            # 4 · linearizacion topologica determinista INDUCIDA por la agenda.
            #     El caso secuencial (una arista, un sucesor) reproduce la lista
            #     enlazada original nodo a nodo.
            for cand in sucesores:
                if cand.kind not in kinds_tray:
                    kinds_tray.add(cand.kind)
                    tray.append(cand)
                if (cand.kind in self.transiciones
                        and cand.kind not in en_frente
                        and cand.kind not in expandidos):
                    frente.append(TareaPendiente(sig_id, cand.kind, cand))
                    en_frente.add(cand.kind)
                    sig_id += 1

        # cierre: con el frente vacio todavia hay que cerrar los recursos (G5).
        if not abortado and not self._auditoria_terminal(gamma):
            abortado = True
            causa_aborto = "LINEAL:RECURSO_HUERFANO"

        completado = not abortado
        n_viol, det = self.auditor(tuple(tray))
        if completado:
            ok_or, causa_or = self.oraculo(tuple(tray))
        else:
            ok_or, causa_or = False, "ABORTADO"

        return Registro(
            completado=completado,
            aceptado_1er=bool(aceptado_1er and completado),
            ok_oraculo=bool(ok_or),
            causa_oraculo=str(causa_or),
            causa_aborto=causa_aborto,
            reintentos=reintentos,
            presentados=presentados,
            admitidos=admitidos,
            rechazados=rechazados,
            rechazos_forma=rech_forma,
            rechazos_norm=rech_norm,
            admitidos_basura=adm_basura,
            viol_inv=int(n_viol),
            det_inv=tuple(det),
            trayectoria=tuple(tray),
        )


# --------------------------------------------------- asercion y contrato RC
def asercion_fail_closed(t: Telemetria, universo: str = "") -> tuple:
    """D3 · asercion fail-closed sobre la guarda semantica.

    Recibe UNA telemetria — la del brazo guardado — a proposito: la firma hace
    IMPOSIBLE por construccion el defecto que tumbo la corrida anterior (sumar
    las violaciones de los tres brazos penaliza al instrumento por medir con
    exito la falla de los brazos de control). El universo se declara, no se
    infiere: UNIVERSO = el brazo guardado, no la suma.
    """
    verde = t.N_viol_invariantes == 0
    u = universo or f"brazo {t.arm}"
    enunciado = (
        "C_s^G == 0 sobre la guarda semantica (D3, fail-closed) · "
        f"universo: {u} · NO la suma de los brazos · "
        f"viol_inv={t.N_viol_invariantes}"
    )
    return verde, enunciado


def contrato_rc(brazos: dict, asercion_verde: bool, n_esperado: int) -> tuple:
    """Codigo de salida del barrido. Mismos escalones que el cierre de v3.

    3 -> la asercion fail-closed enrojecio
    4 -> la telemetria no cubre n_esperado corridas (instrumento incompleto)
    0 -> verde
    Orden: primero la asercion (¿hay corrupcion?), luego la cobertura (¿mide
    todo?). Un RC correcto por el motivo equivocado no discrimina: el segundo
    elemento del par es la causa.
    """
    if not asercion_verde:
        return 3, "ASERCION:VIOL_INVARIANTES>0"
    for k in sorted(brazos):
        if brazos[k].n != n_esperado:
            return 4, f"TELEMETRIA:{k}:N={brazos[k].n}!={n_esperado}"
    return 0, "OK"


# ------------------------------------------------------ puerta de fuga (§0)
# El patron se ENSAMBLA desde fragmentos en tiempo de ejecucion. Si se
# escribiera literal, este mismo archivo seria su primera ocurrencia: es la
# familia "el archivo que declara el criterio es el que el criterio no alcanza".
_TOK_CASO_USO = (
    "CUEN" "TAS",
    "S" "0",
    "LEGS" "_TRUE",
    "B" "_TRUE",
    "TI" "POS",
    "INSTRU" "CCION",
    "DE" "C2",
)


def gate_desacoplamiento(directorio: Optional[str] = None) -> tuple:
    """Puerta de verificacion §0: cero anclas del caso de uso dentro de platino_core/.

    Devuelve (n_hits, rutas) para que el llamador IMPRIMA el par y no elija.
    Un conteo de 0 solo es verde si el patron puede diferir: por eso el
    self-test corre ademas un control POSITIVO sobre un texto centinela.
    """
    d = pathlib.Path(directorio) if directorio else pathlib.Path(__file__).resolve().parent
    pat = re.compile("|".join(_TOK_CASO_USO))
    hits: list[str] = []
    for f in sorted(d.glob("*.py")):
        for i, ln in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if pat.search(ln):
                hits.append(f"{f.name}:{i}")
    return len(hits), tuple(hits)


# --------------------------------------------------------------- self-test
def _self_test() -> int:
    fallos: list[str] = []
    vistos: list[str] = []

    def chk(nombre: str, cond: bool) -> None:
        vistos.append(nombre)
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

    from dataclasses import dataclass as _dc

    from platino_core.adapters import PhiConClase, ScriptedPhi
    from platino_core.guards import Regla

    # ---------------------------------------------------------- dominio juguete
    @_dc(frozen=True)
    class _Carga(Payload):
        n: int

        def __post_init__(self) -> None:
            if isinstance(self.n, bool) or not isinstance(self.n, int) or self.n < 0:
                raise ValueError("CARGA:n")

        def campos(self):
            return (("n", self.n),)

    def _cons(destino: str) -> Constructor:
        def construir(prev, ctx, texto) -> Result:
            try:
                obj = json.loads(texto)
            except Exception:  # noqa: BLE001
                return Err(GuardViolation("FORMA:JSON", GuardKind.LOCAL, True))
            if not isinstance(obj, dict):
                return Err(GuardViolation("FORMA:DICT", GuardKind.LOCAL, True))
            if "n" not in obj:
                return Err(GuardViolation("FORMA:CLAVE", GuardKind.LOCAL, True))
            v = obj["n"]
            if isinstance(v, bool) or not isinstance(v, int):
                return Err(GuardViolation("FORMA:TIPO", GuardKind.LOCAL, True))
            try:
                prov = Provenance(destino, 0 if prev is None else prev.idn + 1,
                                  -1 if prev is None else prev.idn)
                return Ok(State(prov, _Carga(v)))
            except Exception:  # noqa: BLE001
                return Err(GuardViolation("FORMA:CONSTRUCCION", GuardKind.LOCAL, True))

        return construir

    RANGO = Regla("RANGO:n", GuardKind.LOCAL, lambda p: 0 <= p.cand.payload.n <= 9)
    PASO = Regla(
        "PASO:n",
        GuardKind.RELATIONAL,
        lambda p: (p.cand.payload.n == 1) if p.prev is None
        else (p.cand.payload.n == p.prev.payload.n + 1),
    )
    G_TOY = CompositeGuard((RANGO, PASO), "G_toy")
    G_VACIA = CompositeGuard.vacia("G_naive")

    def auditor_toy(tray) -> tuple:
        v: list[str] = []
        for i, s in enumerate(tray):
            if not (0 <= s.payload.n <= 9):
                v.append(f"RANGO:n@{s.idn}")
            if i > 0 and s.payload.n != tray[i - 1].payload.n + 1:
                v.append(f"PASO:n@{s.idn}")
        return len(v), tuple(v)

    def oraculo_toy(tray) -> tuple:
        ns = [s.payload.n for s in tray]
        return (True, "OK") if ns == [0, 1, 2, 3] else (False, f"N_DIVERGEN:{ns}")

    TRANS = {
        "T0": Transicion("T1", _cons("T1"), "raiz -> movimientos"),
        "T1": Transicion("T2", _cons("T2"), "paso intermedio"),
        "T2": Transicion("T3", _cons("T3"), "sumidero"),
    }
    E0 = State(Provenance("T0", 0, -1), _Carga(0))

    class Ctx:
        """Contexto MUTABLE: el adaptador declara la clase de la muestra."""

        def __init__(self) -> None:
            self.clase = ""

        def etiqueta(self) -> str:
            return "ctx-juguete"

    def motor(guarda, policy, arm) -> Engine:
        return Engine(TRANS, guarda, oraculo_toy, auditor_toy, policy, arm=arm)

    print(f"== self-test {HUELLA} · {VERSION} ==")

    # -- S1: brazo guardado con repliegue (2 rechazos, 1 de forma)
    guion1 = (('no-json', '{"n": 1}'), ('{"n": 5}', '{"n": 2}'), ('{"n": 3}',))
    r1 = motor(G_TOY, Policy(1), "C").run(E0, ScriptedPhi(guion1), Ctx(), 1)
    t1 = telemetria(r1)
    reg1 = r1.registros[0]
    chk("S1 completa con repliegue", reg1.completado is True)
    chk("S1 oraculo OK", reg1.ok_oraculo is True and reg1.causa_oraculo == "OK")
    chk("S1 presentados=5", t1.N_presentados == 5)
    chk("S1 admitidos=3", t1.N_admitidos == 3)
    chk("S1 rechazados=2", t1.N_rechazados == 2)
    chk("S1 rechazos de forma=1", t1.N_rechazos_forma == 1)
    chk("S1 reintentos=2 [2/1]",
        t1.N_reintentos == 2 and t1.R_bar == 2.0 and t1.denominador_R_bar == 1)
    chk("S1 aceptado_1er=False (uso presupuesto)", reg1.aceptado_1er is False)
    chk("S1 primer intento limpio=0", t1.N_prim_intento == 0)
    chk("S1 C_s=0.0 [0/1]", t1.C_s == 0.0 and t1.denominador_C_s == 1)
    chk("S1 T_f=1.0 [1/1]", t1.T_f == 1.0 and t1.denominador_T_f == 1)
    chk("S1 FP_G=0.0 [0/2]", t1.FP_G == 0.0 and t1.denominador_FP_G == 2)
    chk("S1 aux FN_G=0.0 [0/3]", t1.FN_G == 0.0 and t1.denominador_FN_G == 3)
    chk("S1 viol_inv=0", t1.N_viol_invariantes == 0)
    chk("S1 trayectoria de 4 nodos", len(r1.registros[0].trayectoria) == 4)
    chk("S1 el estado inicial es el mismo objeto (no copia)",
        r1.registros[0].trayectoria[0] is E0)
    chk("S1 el motor no toco el estado inicial", E0.digest() == _Carga(0).digest())
    chk("S1 la guarda viaja en el resultado", r1.guarda == "G_toy")

    # -- S2: presupuesto de UN intento -> aborta y declara sin objeto
    guion2 = (('{"n": 1}',), ('{"n": 5}',))
    r2 = motor(G_TOY, Policy(0), "C").run(E0, ScriptedPhi(guion2), Ctx(), 1)
    t2 = telemetria(r2)
    reg2 = r2.registros[0]
    chk("S2 aborta en el paso 2", reg2.completado is False)
    chk("S2 causa de aborto = PASO:n", reg2.causa_aborto == "PASO:n")
    chk("S2 presentados=2 admitidos=1 rechazados=1",
        (reg2.presentados, reg2.admitidos, reg2.rechazados) == (2, 1, 1))
    chk("S2 T_f=0.0 [0/1]", t2.T_f == 0.0)
    chk("S2 C_s es None (sin terminadas)", t2.C_s is None and t2.denominador_C_s == 0)
    chk("S2 R_bar es None (sin terminadas)", t2.R_bar is None)
    chk("S2 sin_objeto declara (C_s, R_bar)", t2.sin_objeto() == ("C_s", "R_bar"))
    chk("S2 FP_G definido aunque aborte (0.0 [0/1])",
        t2.FP_G == 0.0 and t2.denominador_FP_G == 1)
    chk("S2 oraculo no corre sobre trayectoria truncada",
        reg2.causa_oraculo == "ABORTADO")
    chk("S2 el registro NO se declara aceptado_1er", reg2.aceptado_1er is False)

    # -- S3: la clase NORM la declara el ADAPTADOR y el motor la lee despues
    r3 = motor(G_TOY, Policy(0), "C").run(
        E0, PhiConClase(ScriptedPhi(guion2), "NORM"), Ctx(), 1
    )
    t3 = telemetria(r3)
    chk("S3 el rechazo normativo mueve FP_G: 1.0 [1/1]",
        t3.FP_G == 1.0 and t3.denominador_FP_G == 1)
    chk("S3 sin contexto inyectado FP_G era 0.0 (diferencia = el objeto)",
        t3.FP_G != t2.FP_G)

    # -- S4: basura admitida (la guarda no mira la semantica del texto limpio)
    guion_limpio = (('{"n": 1}',), ('{"n": 2}',), ('{"n": 3}',))
    r4 = motor(G_TOY, Policy(0), "C").run(
        E0, PhiConClase(ScriptedPhi(guion_limpio), "SEM"), Ctx(), 1
    )
    t4 = telemetria(r4)
    chk("S4 completa limpio", r4.registros[0].completado is True)
    chk("S4 aux FN_G=1.0 [3/3]", t4.FN_G == 1.0 and t4.denominador_FN_G == 3)
    chk("S4 C_s=0.0 [0/1] con la guarda puesta", t4.C_s == 0.0)

    # -- S5: CONTROL DE LA PUERTA (must-fail). Sin guarda: termina, corrompe.
    guion5 = (('{"n": 1}',), ('{"n": 2}',), ('{"n": 7}',))
    r5 = motor(G_VACIA, Policy(0), "B").run(E0, ScriptedPhi(guion5), Ctx(), 1)
    t5 = telemetria(r5)
    verde5, enunciado5 = asercion_fail_closed(t5)
    chk("S5 el brazo sin guarda TERMINA", r5.registros[0].completado is True)
    chk("S5 y el oraculo lo declara divergente", r5.registros[0].ok_oraculo is False)
    chk("S5 el auditor ve 1 violacion", t5.N_viol_invariantes == 1)
    chk("S5 C_s=1.0 [1/1] (termina todo, corrompe todo)", t5.C_s == 1.0)
    chk("S5 la asercion D3 enrojece", verde5 is False)
    chk("S5 el enunciado declara su universo",
        "universo: brazo B" in enunciado5 and "NO la suma" in enunciado5)
    chk("S5 contrato_rc -> 3", contrato_rc({"B": r5}, verde5, 1)[0] == 3)
    chk("S5 la causa del 3 es la asercion",
        contrato_rc({"B": r5}, verde5, 1)[1] == "ASERCION:VIOL_INVARIANTES>0")

    # -- S5b: el mismo guion con la guarda puesta: aborta (el par discrimina)
    r5b = motor(G_TOY, Policy(0), "C").run(E0, ScriptedPhi(guion5), Ctx(), 1)
    t5b = telemetria(r5b)
    chk("S5b mismo guion con guarda: NO termina", r5b.registros[0].completado is False)
    chk("S5b causa APL del paso", r5b.registros[0].causa_aborto == "PASO:n")
    chk("S5b C_s=None y sin_objeto lo declara", t5b.C_s is None)
    chk("S5b la asercion del brazo guardado es verde",
        asercion_fail_closed(t5b)[0] is True)
    chk("S5b el par (B termina corrupto / C aborta) es la medida",
        asercion_fail_closed(t5)[0] is False and asercion_fail_closed(t5b)[0] is True)

    # -- S6: cobertura de la telemetria (instrumento incompleto)
    chk("S6 contrato_rc -> 4 si N != n_esperado",
        contrato_rc({"C": r1}, True, 99)[0] == 4)
    chk("S6 la causa del 4 nombra el brazo y la cuenta",
        contrato_rc({"C": r1}, True, 99)[1] == "TELEMETRIA:C:N=1!=99")
    chk("S6 verde con cobertura correcta", contrato_rc({"C": r1}, True, 1) == (0, "OK"))

    # -- S7: error de programacion, no de objeto (fail-fast declarado)
    malo = {k: Transicion("OTRO", v.construir, v.descripcion) for k, v in TRANS.items()}
    eng_malo = Engine(malo, G_TOY, oraculo_toy, auditor_toy, Policy(0), arm="C")
    lanza("S7 destino declarado != kind construido",
          lambda: eng_malo.run(E0, ScriptedPhi(guion_limpio), Ctx(), 1),
          "CONTRATO:DESTINO")

    # -- S8: puerta de fuga §0 con CONTROL POSITIVO (el patron puede diferir)
    n_hits, hits = gate_desacoplamiento()
    chk("S8 platino_core/ sin anclas del caso de uso", n_hits == 0)
    if n_hits:
        for h in hits[:8]:
            print("       hit:", h)
    centinela = pathlib.Path("/tmp/_gate_core_control_positivo_20261013")
    centinela.mkdir(parents=True, exist_ok=True)
    (centinela / "falso.py").write_text(
        "# " + _TOK_CASO_USO[0] + " " + _TOK_CASO_USO[2] + "\n", encoding="utf-8"
    )
    n_pos, _ = gate_desacoplamiento(str(centinela))
    chk("S8 control POSITIVO: el patron SI ve el centinela", n_pos == 1)
    for f in centinela.glob("*"):
        f.unlink()
    centinela.rmdir()

    # -- S9: presupuesto ratificado y validacion de Policy
    chk("S9 Policy(0).presupuesto == 1", Policy(0).presupuesto == 1)
    chk("S9 Policy(6).presupuesto == 7 (ratificado)", Policy(6).presupuesto == 7)
    lanza("S9 max_reintentos negativo", lambda: Policy(-1), "POL:max_reintentos")
    lanza("S9 max_reintentos bool", lambda: Policy(True), "POL:max_reintentos")

    # -- S10: los tres brazos son DATOS, no ramas del motor
    chk("S10 brazo A = Policy(0) + guarda vacia",
        motor(G_VACIA, Policy(0), "A").policy.presupuesto == 1)
    chk("S10 brazo B y C comparten presupuesto",
        motor(G_VACIA, Policy(3), "B").policy.presupuesto
        == motor(G_TOY, Policy(3), "C").policy.presupuesto)
    chk("S10 el sumidero se declara", motor(G_TOY, Policy(0), "C").sumideros == ("T3",))

    # -- S11: agenda determinista (worklist) sobre el grafo fork-join
    #        N0 -> {N1A, N1B} -> N2. La cadena secuencial es el caso de UNA arista.
    def _cons_nodo(destino: str, n: int) -> Constructor:
        """Constructor PLANO: fija el kind y la carga. Sin JSON, sin guarda."""

        def construir(prev, ctx, texto) -> Result:
            prov = Provenance(destino, 0 if prev is None else prev.idn + 1,
                              -1 if prev is None else prev.idn)
            return Ok(State(prov, _Carga(n)))

        return construir

    ORDEN_DAG = {"N0": 0, "N1A": 1, "N1B": 1, "N2": 2}

    def auditor_dag(tray) -> tuple:
        v = [f"TOPO:{s.kind}" for i, s in enumerate(tray)
             if i > 0 and ORDEN_DAG[s.kind] < ORDEN_DAG[tray[i - 1].kind]]
        return len(v), tuple(v)

    def oraculo_dag(tray) -> tuple:
        ks = [s.kind for s in tray]
        return (True, "OK") if set(ks) == {"N0", "N1A", "N1B", "N2"} else (False, f"NODOS:{ks}")

    def phi_dag(prev, ctx) -> str:
        return "borde"

    G_DAG = CompositeGuard.vacia("G_dag")
    RAIZ = State(Provenance("N0", 0, -1), _Carga(0))

    def juguete(insumos_b, salidas_b, salidas_raiz=("ta", "tb"),
                regimen="LINEAL_ESTRICTO", admisibles=()) -> Engine:
        toy = {
            "N0": TransicionDAG(
                "N0",
                (Rama("N1A", construir=_cons_nodo("N1A", 1)),
                 Rama("N1B", construir=_cons_nodo("N1B", 2))),
                insumos_exigidos=(), salidas=salidas_raiz,
                construir=_cons_nodo("N1A", 1), descripcion="fork"),
            "N1A": TransicionDAG(
                "N1A", (Rama("N2", construir=_cons_nodo("N2", 3)),),
                insumos_exigidos=("ta",), salidas=("ra",),
                construir=_cons_nodo("N2", 3), descripcion="rama A"),
            "N1B": TransicionDAG(
                "N1B", (Rama("N2", construir=_cons_nodo("N2", 3)),),
                insumos_exigidos=insumos_b, salidas=salidas_b,
                construir=_cons_nodo("N2", 3), descripcion="rama B"),
            "N2": TransicionDAG(
                "N2", (), insumos_exigidos=("ra", "rb"), salidas=(),
                descripcion="join"),
        }
        return Engine(toy, G_DAG, oraculo_dag, auditor_dag, Policy(0), arm="C",
                      regimen=regimen, recursos_admisibles=admisibles)

    # S11a · flujo balanceado: la agenda completa y Gamma_final queda vacio
    r11a = juguete(("tb",), ("rb",)).run(RAIZ, phi_dag, Ctx(), 1)
    reg11a = r11a.registros[0]
    chk("S11a fork-join balanceado COMPLETA", reg11a.completado is True)
    chk("S11a linearizacion topologica determinista N0,N1A,N1B,N2",
        tuple(s.kind for s in reg11a.trayectoria) == ("N0", "N1A", "N1B", "N2"))
    chk("S11a sin violaciones y sin fuga (el cierre estricto fue el que valido)",
        telemetria(r11a).N_viol_invariantes == 0 and reg11a.causa_aborto == "")

    # S11b · colision: las DOS ramas consumen la misma variable -> 0 (no None)
    r11b = juguete(("ta",), ("rb",)).run(RAIZ, phi_dag, Ctx(), 1)
    reg11b = r11b.registros[0]
    chk("S11b la colision de ramas NO completa", reg11b.completado is False)
    chk("S11b la causa del fold es LINEAL:DOBLE_CONSUMO",
        reg11b.causa_aborto == "LINEAL:DOBLE_CONSUMO")

    # S11c · fuga: una salida de la raiz que ninguna rama consume
    r11c = juguete((), ("rb",), salidas_raiz=("ta", "tb")).run(RAIZ, phi_dag, Ctx(), 1)
    reg11c = r11c.registros[0]
    chk("S11c la fuga al sumidero NO completa", reg11c.completado is False)
    chk("S11c la causa del cierre es LINEAL:RECURSO_HUERFANO",
        reg11c.causa_aborto == "LINEAL:RECURSO_HUERFANO")

    # S11d · el MISMO grafo con la fuga ADMISIBLE: el regimen AFIN la tolera
    r11d = juguete((), ("rb",), salidas_raiz=("ta", "tb"),
                   regimen="AFIN", admisibles=("tb",)).run(RAIZ, phi_dag, Ctx(), 1)
    reg11d = r11d.registros[0]
    chk("S11d la fuga admisible en AFIN COMPLETA", reg11d.completado is True)
    chk("S11d el par (estricto rojo / afin verde) aisla la auditoria terminal",
        reg11c.completado is False and reg11d.completado is True)

    # S11e · G7: la Transicion clasica se normaliza sin cambiar NINGUNA lectura
    eng_norm = Engine(TRANS, G_TOY, oraculo_toy, auditor_toy, Policy(0), arm="C")
    chk("S11e la Transicion clasica normaliza al MISMO sumidero (T3,)",
        eng_norm.sumideros == ("T3",))
    chk("S11e toda entrada normalizada es un TransicionDAG",
        all(isinstance(t, TransicionDAG) for t in eng_norm.transiciones.values()))
    chk("S11e la cadena degenerada conserva una sola arista por nodo",
        all(len(t.destinos) == 1 for t in eng_norm.transiciones.values()))
    chk("S11e el DAG de juguete declara el sumidero del JOIN (vacio)",
        juguete(("tb",), ("rb",)).sumideros == ())
    lanza("S11e origen desalineado",
          lambda: Engine({"X": TransicionDAG("Y", (Rama("Z", construir=_cons_nodo("Z", 1)),))},
                         G_TOY, oraculo_toy, auditor_toy, Policy(0)),
          "ENG:origen_desalineado")
    lanza("S11e regimen desconocido",
          lambda: Engine(TRANS, G_TOY, oraculo_toy, auditor_toy, Policy(0), regimen="OTRO"),
          "ENG:regimen")
    lanza("S11e arista sin constructor en el DAG ni en la arista",
          lambda: TransicionDAG("A", (Rama("B"),)),
          "TRD:construir")
    lanza("S11e entrada que no es Transicion ni TransicionDAG",
          lambda: Engine({"A": "no-es-transicion"}, G_TOY, oraculo_toy, auditor_toy, Policy(0)),
          "ENG:transicion_mal_formada")

    print(f"-- fallos: {len(fallos)}")
    if fallos:
        for f in fallos:
            print("   ROJO:", f)
        return 2
    print(
        f"VEREDICTO: VERDE · el motor se sostiene "
        f"({len(vistos)} comprobaciones, todas verdes)"
    )
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(_self_test())
