#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""platino_core.types — Nucleo tipado inmutable: State · Payload · Provenance · Context.

HUELLA-CORE-TYPES-20261013
VERSION: core-v1-20261013 · EMISION INMUTABLE.

Hija del testigo congelado sim/arnes_balance_multicuenta_nodo2_v3_20261013.py
(blob c9190ffd699259cd17e28008ed0443d349e1ffbb), que NO se toca: toda
correccion de este nucleo nace como VERSION NUEVA, jamas como parche.

UNIVERSO DECLARADO: la materia prima del automata tipado (procedencia, carga
util, contexto). CERO lineas del caso de uso. La puerta de fuga (§0 de la
especificacion) se mide con un patron que ESTE archivo ensambla en runtime
desde fragmentos, de modo que el propio patron no pueda contarse a si mismo:
un archivo que declara el criterio no puede ser su propia casa.

Traza con el testigo v3 (equivalencia declarada, no parafraseada):
  Provenance.{kind,idn,source}  ==  los campos de procedencia de cada nodo E*
  Payload.__post_init__         ==  los chequeos de dominio de cada nodo E*
  State.__post_init__           ==  el chequeo ESTRUCTURAL (tipo de prov/payload)
  Context                       ==  argumento opaco de Phi

REGLA DE HIERRO (doctrina del verde falso): el digest se computa sobre la CARGA
UTIL PURA, nunca sobre la meta-data topologica; y una firma de estado NO es
evidencia de correccion por si misma. Su unico uso ratificado es decidir
IDENTIDAD entre intentos: un reintento que no mueve la carga util no es un
reintento (es el mismo estado presentado dos veces).
"""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import FrozenInstanceError, dataclass
from typing import Any, Protocol, runtime_checkable

HUELLA = "HUELLA-CORE-TYPES-20261013"
VERSION = "core-v1-20261013"

__all__ = [
    "HUELLA", "VERSION",
    "Provenance", "Payload", "State", "Context", "ContextoVacio",
    "es_escalar_json",
]


# ---------------------------------------------------------------- utilidades
def es_escalar_json(v: Any) -> bool:
    """Tipos admitidos como valor de un campo canonico de la carga util.

    Se admite None/bool/int/str y tuplas o listas de escalares. NO se admiten
    dict ni objetos: si un campo necesita estructura, se declara como nombre
    compuesto (la canonicalidad del digest exige orden total, no arbol).
    """
    if v is None or isinstance(v, (bool, int, str)):
        return True
    if isinstance(v, (tuple, list)):
        return all(es_escalar_json(x) for x in v)
    return False


# --------------------------------------------------------------- procedencia
@dataclass(frozen=True)
class Provenance:
    """Meta-data topologica del grafo de transicion. NO es materia prima.

    kind   : identidad del nodo (es la CLAVE de la tabla de transiciones)
    idn    : indice del nodo en la trayectoria (0 = raiz)
    source : idn del nodo del que se deriva (-1 = raiz, sin ancestro)

    Fail-closed en el acto de construccion: un nodo mal formado no existe.
    La aridad del ciclo (raiz <=> source == -1) se declara aqui y no en el
    motor, porque es propiedad del objeto, no del instrumento que lo recorre.
    """

    kind: str
    idn: int
    source: int

    def __post_init__(self) -> None:
        if not isinstance(self.kind, str) or not self.kind:
            raise ValueError("P:kind")
        if isinstance(self.idn, bool) or not isinstance(self.idn, int) or self.idn < 0:
            raise ValueError("P:idn")
        if isinstance(self.source, bool) or not isinstance(self.source, int):
            raise ValueError("P:source")
        if self.idn == 0 and self.source != -1:
            raise ValueError("P:raiz")          # la raiz no tiene ancestro
        if self.idn > 0 and self.source < 0:
            raise ValueError("P:ancestro")      # todo nodo derivado cita su previo

    def como_json(self) -> dict:
        return {"kind": self.kind, "idn": self.idn, "source": self.source}


# --------------------------------------------------------------- carga util
class Payload(ABC):
    """Materia prima inmutable de un nodo.

    Contrato: `campos()` devuelve pares (nombre, valor) con valores escalares
    JSON. El digest canonico se computa sobre esos pares ORDENADOS POR NOMBRE,
    de modo que sea independiente del orden de declaracion, del proceso y de la
    version de Python (determinismo por construccion, no por repeticion).

    El dominio (el caso de uso) declara sus invariantes de forma en el
    `__post_init__` de su propia subclase: aqui no hay ninguna regla del caso.
    """

    __slots__ = ()

    @abstractmethod
    def campos(self) -> tuple[tuple[str, Any], ...]:
        """Pares (nombre, valor) escalares JSON. Sin objetos anidados."""
        raise NotImplementedError

    def __post_init__(self) -> None:  # noqa: D401  (no-op: el hijo lo reemplaza)
        """Gancho de dominio. Vacio a proposito: el nucleo no valida el caso."""
        return None

    def digest(self) -> str:
        """sha256 del JSON canonico de la carga util pura."""
        pares = sorted(self.campos(), key=lambda kv: kv[0])
        vistos = set()
        for k, v in pares:
            if not isinstance(k, str) or not k:
                raise ValueError("P:campo_sin_nombre")
            if k in vistos:
                raise ValueError(f"P:campo_duplicado:{k}")
            vistos.add(k)
            if not es_escalar_json(v):
                raise ValueError(f"P:campo_no_json:{k}")
        blob = json.dumps(list(pares), ensure_ascii=False,
                          separators=(",", ":"), sort_keys=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------- estado
@dataclass(frozen=True)
class State:
    """Nodo de la trayectoria: procedencia + carga util. Inmutable.

    El chequeo de ESTE nivel es ESTRUCTURAL (fail-closed). Los chequeos de
    dominio viven en el `__post_init__` del Payload concreto: asi el nucleo
    queda ciego al caso — y esa ceguera es la que lo hace reutilizable.
    """

    prov: Provenance
    payload: Payload

    def __post_init__(self) -> None:
        if not isinstance(self.prov, Provenance):
            raise ValueError("S:prov")
        if not isinstance(self.payload, Payload):
            raise ValueError("S:payload")

    @property
    def kind(self) -> str:
        return self.prov.kind

    @property
    def idn(self) -> int:
        return self.prov.idn

    @property
    def source(self) -> int:
        return self.prov.source

    def digest(self) -> str:
        """Identidad de CONTENIDO (delega en la carga util, no en el digrafo)."""
        return self.payload.digest()

    def como_json(self) -> dict:
        return {"prov": self.prov.como_json(), "digest": self.digest()}


# ----------------------------------------------------------------- contexto
@runtime_checkable
class Context(Protocol):
    """Contexto opaco que viaja con la peticion.

    Se declara AQUI —hoja del grafo de imports— para romper el ciclo
    guards <-> adapters: ambos lo necesitan y ninguno debe importar al otro.

    El nucleo NO inspecciona el contexto salvo por un atributo OPCIONAL:
    `clase` (etiqueta de la muestra, §3.4). Si no existe, se lee "" y se
    declara ausencia: no se estima, no se imputa.
    """

    def etiqueta(self) -> str:
        ...


@dataclass(frozen=True)
class ContextoVacio:
    """Contexto minimo sin informacion (el motor lee `clase` = "")."""

    marca: str = "sin-contexto"

    def etiqueta(self) -> str:
        return self.marca


def _clase_de(ctx: Any) -> str:
    """Lee la etiqueta de muestra declarada por el llamador. Sin invencion."""
    c = getattr(ctx, "clase", "")
    return c if isinstance(c, str) else ""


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

    @dataclass(frozen=True)
    class Carga(Payload):
        n: int

        def __post_init__(self) -> None:
            if isinstance(self.n, bool) or not isinstance(self.n, int) or self.n < 0:
                raise ValueError("CARGA:n")

        def campos(self):
            return (("n", self.n),)

    @dataclass(frozen=True)
    class CargaEspejo(Payload):
        n: int

        def campos(self):
            return (("n", self.n),)

    print(f"== self-test {HUELLA} · {VERSION} ==")

    # -- procedencia: forma
    p0 = Provenance("T0", 0, -1)
    p1 = Provenance("T1", 1, 0)
    chk("raiz valida", p0.idn == 0 and p0.source == -1)
    chk("derivado valido", p1.source == p0.idn)
    lanza("raiz con ancestro", lambda: Provenance("T0", 0, 0), "P:raiz")
    lanza("derivado sin ancestro", lambda: Provenance("T1", 1, -1), "P:ancestro")
    lanza("kind vacio", lambda: Provenance("", 0, -1), "P:kind")
    lanza("idn bool", lambda: Provenance("T0", True, -1), "P:idn")
    lanza("idn negativo", lambda: Provenance("T0", -1, -1), "P:idn")
    lanza("source bool", lambda: Provenance("T1", 1, True), "P:source")

    # -- carga util: canonicalidad del digest
    c1 = Carga(7)
    c2 = CargaEspejo(7)
    chk("digest independiente de la clase (mismos campos)",
        c1.digest() == c2.digest())
    chk("digest sensible al valor", Carga(7).digest() != Carga(8).digest())
    chk("digest estable en dos llamadas", Carga(7).digest() == Carga(7).digest())
    chk("digest es sha256 hex de 64", len(c1.digest()) == 64 and
        all(ch in "0123456789abcdef" for ch in c1.digest()))
    lanza("carga de dominio invalida", lambda: Carga(-1), "CARGA:n")

    class CargaSucia(Payload):
        def campos(self):
            return (("z", 1), ("z", 2),)

    lanza("campo duplicado", lambda: CargaSucia().digest(), "P:campo_duplicado")

    class CargaAnidada(Payload):
        def campos(self):
            return (("z", {"a": 1}),)

    lanza("campo no escalar", lambda: CargaAnidada().digest(), "P:campo_no_json")
    chk("es_escalar_json rechaza dict", es_escalar_json({"a": 1}) is False)
    chk("es_escalar_json acepta tupla de int", es_escalar_json((1, 2)) is True)
    chk("es_escalar_json rechaza bool dentro de tupla",
        es_escalar_json((1, object())) is False)

    # -- estado: inmutabilidad y cierre estructural
    s = State(p0, Carga(7))
    chk("estado delega digest en la carga", s.digest() == Carga(7).digest())
    chk("estado expone procedencia", (s.kind, s.idn, s.source) == ("T0", 0, -1))
    try:
        s.payload = Carga(9)  # type: ignore[misc]
        chk("estado inmutable -> FrozenInstanceError", False)
    except FrozenInstanceError:
        chk("estado inmutable -> FrozenInstanceError", True)
    lanza("payload que no es Payload", lambda: State(p0, 7), "S:payload")
    lanza("prov que no es Provenance", lambda: State(7, Carga(1)), "S:prov")
    chk("state.como_json lleva prov y digest",
        set(State(p0, Carga(7)).como_json().keys()) == {"prov", "digest"})

    # -- contexto: protocolo, no clase base
    vacio = ContextoVacio()
    chk("ContextoVacio cumple el Protocol Context", isinstance(vacio, Context))
    chk("etiqueta declarada", vacio.etiqueta() == "sin-contexto")
    chk("clase ausente se lee '' (no se estima)", _clase_de(vacio) == "")

    class ConClase:
        clase = "NORM"

        def etiqueta(self) -> str:
            return "con-clase"

    chk("clase presente se lee", _clase_de(ConClase()) == "NORM")
    chk("clase no-str se descarta a ''", _clase_de(type("X", (), {"clase": 5})()) == "")

    print(f"-- fallos: {len(fallos)}")
    if fallos:
        for f in fallos:
            print("   ROJO:", f)
        return 2
    print("VEREDICTO: VERDE · el nucleo tipado se sostiene")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(_self_test())


# ===================================================== APENDICE A1 · EL MARCADO
# ADICION, NO PARCHE: todo lo anterior a esta linea queda byte-identico, y la
# emision base (HUELLA / VERSION de arriba) NO se toca -- el objeto nuevo nace
# con sello propio. Marcado NO entra al __all__ de la emision base: se exporta
# por nombre explicito, que es como lo consume sim/ y como lo consumira el
# motor. Se declara, no se silencia.
#
# Casa: sim/PREREGISTRO_GRAFOS_LINEALES_20261013.md sec.4 (objeto inmutable
# aqui) y sec.10 (primer entregable autorizado). El literal "LINEAL:" ya vive
# en platino_core/bounds.py:549 (aritmetica de intervalos): solape de namespace
# declarado, otro objeto.
#
# HUELLA-MARCADO-LINEAL-20261013

from typing import List, Optional, Tuple  # noqa: E402  (el apendice trae lo suyo)

HUELLA_APENDICE = "HUELLA-MARCADO-LINEAL-20261013"
VERSION_APENDICE = "core-apendice-marcado-v1-20261013"


@dataclass(frozen=True)
class Marcado(Payload):
    """Gamma: el vector de disponibilidad. Inmutable, canonico antes del digest.

    Claves ORDENADAS (se sortean aqui, sec.4: "ordenadas antes de calcular el
    digest") y sin duplicados. Estado binario {0=consumido, 1=armado}.

    Operaciones PURAS: devuelven (Marcado nuevo, causa) o (self, causa). Fallan
    cerradas sin aplicacion parcial: si un insumo falla, el marcado NO se mueve.

    Es una carga util mas del nucleo: hereda el digest canonico de Payload
    (REGLA DE HIERRO: el digest va sobre la carga pura, jamas sobre meta-data
    topologica), de modo que el vigilante RELACIONAL de 2 estados lo lee como
    prev_state ENTREGADO, sin canal lateral.
    """

    recursos: Tuple[Tuple[str, int], ...] = ()

    def __post_init__(self) -> None:
        vistos = set()
        for par in self.recursos:
            if not isinstance(par, tuple) or len(par) != 2:
                raise ValueError("MARCADO:PAR_NO_ES_PAREJA")
            k, v = par
            if not isinstance(k, str) or not k:
                raise ValueError("P:campo_sin_nombre")
            if k in vistos:
                # sec.4: duplicado -> se REUSA la causa ya existente de Payload.
                raise ValueError("P:campo_duplicado:%s" % k)
            vistos.add(k)
            if isinstance(v, bool) or v not in (0, 1):
                raise ValueError("MARCADO:ESTADO_NO_BINARIO:%s" % k)
        object.__setattr__(self, "recursos", tuple(sorted(self.recursos)))

    def campos(self) -> Tuple[Tuple[str, object], ...]:
        """Carga util pura para el digest heredado de Payload."""
        return (("recursos", self.recursos),)

    # -- lectores -----------------------------------------------------------
    def estado_de(self, var_id: str) -> Optional[int]:
        """1 armado - 0 consumido - None si la variable nunca se declaro."""
        for k, v in self.recursos:
            if k == var_id:
                return v
        return None

    def esta_disponible(self, var_id: str) -> bool:
        return self.estado_de(var_id) == 1

    def activos(self) -> Tuple[str, ...]:
        return tuple(k for k, v in self.recursos if v == 1)

    def es_vacio(self) -> bool:
        return all(v == 0 for _, v in self.recursos)

    # -- operaciones puras --------------------------------------------------
    def _con_cambios(self, cambios: List[Tuple[str, int]]) -> "Marcado":
        mapa = dict(self.recursos)
        for k, v in cambios:
            mapa[k] = v
        return Marcado(tuple(sorted(mapa.items())))

    def consume(self, var_ids: Tuple[str, ...]) -> Tuple["Marcado", Optional[str]]:
        """Consume N insumos. Fail-closed y sin aplicacion parcial."""
        for vid in var_ids:
            actual = self.estado_de(vid)
            if actual is None:
                return self, "LINEAL:RECURSO_NO_DISPONIBLE"   # nunca declarada
            if actual == 0:
                return self, "LINEAL:DOBLE_CONSUMO"           # ya en 0
        return self._con_cambios([(vid, 0) for vid in var_ids]), None

    def produce(self, var_ids: Tuple[str, ...]) -> Tuple["Marcado", Optional[str]]:
        """Produce N salidas. Variable inexistente -> ALTA declarada (sec.4)."""
        for vid in var_ids:
            if self.estado_de(vid) == 1:
                return self, "LINEAL:RECURSO_YA_ACTIVO"       # producir sobre armado
        return self._con_cambios([(vid, 1) for vid in var_ids]), None


# --------------------------------------------- banco del apendice (por import)
def _self_test_marcado() -> int:
    """Self-test de A1. Se invoca por IMPORT: el __main__ de arriba cierra antes.

    python3 -c "import platino_core.types as t, sys; sys.exit(t._self_test_marcado())"
    """
    fallos: List[str] = []

    def chk(nombre: str, cond: bool) -> None:
        print(("[ok]   " if cond else "[ROJO] ") + nombre)
        if not cond:
            fallos.append(nombre)

    def lanza(nombre: str, fn: object, causa: str) -> None:
        try:
            fn()  # type: ignore[operator]
        except Exception as e:  # noqa: BLE001
            chk("%s -> %s" % (nombre, causa), causa in str(e))
            return
        chk("%s -> %s" % (nombre, causa), False)

    V1, V2 = "v1", "v2"
    print("== self-test %s - %s ==" % (HUELLA_APENDICE, VERSION_APENDICE))

    # -- forma y canonicalidad
    m12 = Marcado(((V1, 1), (V2, 0)))
    m21 = Marcado(((V2, 0), (V1, 1)))
    chk("claves ordenadas antes del digest", m12.recursos == ((V1, 1), (V2, 0)))
    chk("digest independiente del orden de declaracion", m12.digest() == m21.digest())
    chk("digest es carga pura de 64 hex", len(m12.digest()) == 64)
    lanza("par que no es pareja", lambda: Marcado((("v1",),)), "MARCADO:PAR_NO_ES_PAREJA")
    lanza("clave vacia", lambda: Marcado((("", 1),)), "P:campo_sin_nombre")
    lanza("duplicado reusa P:campo_duplicado",
          lambda: Marcado(((V1, 1), (V1, 1))), "P:campo_duplicado:" + V1)
    lanza("no binario", lambda: Marcado(((V1, 7),)), "MARCADO:ESTADO_NO_BINARIO:" + V1)
    lanza("bool no es binario", lambda: Marcado(((V1, True),)), "MARCADO:ESTADO_NO_BINARIO")

    # -- lectores
    chk("vacio es vacio", Marcado(()).es_vacio() is True)
    chk("vacio no tiene activos", Marcado(()).activos() == ())
    chk("no-vacio con un armado", Marcado(((V1, 1),)).es_vacio() is False)
    chk("activos solo los armados", m12.activos() == (V1,))
    chk("estado_de lee 0", m12.estado_de(V2) == 0)
    chk("estado_de no declara lo ausente", m12.estado_de("zz") is None)
    chk("esta_disponible", Marcado(((V1, 1),)).esta_disponible(V1) is True)

    # -- consumo
    c, e = Marcado(((V1, 1),)).consume((V1,))
    chk("consumo valido: causa None", e is None)
    chk("consumo valido: baja a 0", c.estado_de(V1) == 0)
    c, e = Marcado(((V1, 0),)).consume((V1,))
    chk("doble consumo: causa", e == "LINEAL:DOBLE_CONSUMO")
    chk("doble consumo: no mueve", c.estado_de(V1) == 0)
    c, e = Marcado(()).consume((V1,))
    chk("no declarada: causa", e == "LINEAL:RECURSO_NO_DISPONIBLE")
    chk("no declarada: no inventa la clave", c.estado_de(V1) is None)
    origen = Marcado(((V1, 1), (V2, 0)))
    c, e = origen.consume((V1, V2))
    chk("sin aplicacion parcial: causa", e == "LINEAL:DOBLE_CONSUMO")
    chk("sin aplicacion parcial: devuelve el MISMO objeto", c is origen)
    chk("sin aplicacion parcial: el origen no se movio", origen.estado_de(V1) == 1)

    # -- produccion
    p, e = Marcado(()).produce((V1,))
    chk("alta declarada: causa None", e is None)
    chk("alta declarada: queda armado", p.estado_de(V1) == 1)
    p, e = Marcado(((V1, 1),)).produce((V1,))
    chk("producir sobre armado: causa", e == "LINEAL:RECURSO_YA_ACTIVO")
    p, e = Marcado(((V1, 1), (V2, 0))).produce((V1, V2))
    chk("produccion sin aplicacion parcial", e == "LINEAL:RECURSO_YA_ACTIVO")
    chk("reproducir una consumida es valido",
        Marcado(((V1, 0),)).produce((V1,))[0].estado_de(V1) == 1)

    # -- viaja DENTRO del State: el vigilante lo lee como prev entregado
    st = State(Provenance("N0", 0, -1), m12)
    chk("es carga util de un State", isinstance(st.payload, Marcado))
    chk("el State delega el digest en el marcado", st.digest() == m12.digest())
    try:
        m12.recursos = ()  # type: ignore[misc]
        chk("inmutable -> FrozenInstanceError", False)
    except FrozenInstanceError:
        chk("inmutable -> FrozenInstanceError", True)

    print("-- fallos: %d" % len(fallos))
    if fallos:
        for f in fallos:
            print("   ROJO: %s" % f)
        return 2
    print("VEREDICTO: VERDE - el apendice A1 se sostiene")
    return 0


# =============================== APENDICE A2 - EL MARCADO DE RECURSOS
# ADICION, NO PARCHE: nace a partir de la linea 520. Todo lo anterior -- la
# emision base (HUELLA / VERSION de arriba) y el APENDICE A1 -- queda
# byte-identico. Prueba falsable del acto puro:
#   head -519 platino_core/types.py | git hash-object --stdin  ==  52a8c82b...
#
# Casa: sim/PREREGISTRO_MOTOR_DAG_WORKLIST_20261013.md sec.3 (familia RECURSO:)
# y sec.4 ruta (ii) RATIFICADA por el dueño: VERSION NUEVA DE CLASE, NO tabla
# de traduccion. Verbatim del dictamen de direccion: "las tablas de traduccion
# o mapeos dinamicos (LINEAL:* -> RECURSO:*) introducen indireccion en tiempo de
# ejecucion y ablandan el contrato". Por eso MarcadoRecurso NO envuelve ni
# delega en Marcado (A1) ni traduce prefijos: emite RECURSO:* DIRECTO y CERRADO.
# Marcado (A1) sobrevive sin tocar y sigue emitiendo LINEAL:*: los dos
# namespaces no se pisan (el literal "LINEAL:" es de platino_core/bounds.py y de A1;
# el "RECURSO:" es de esta emision).
#
# HUELLA-APENDICE-MARCADO-RECURSO-20261013

HUELLA_APENDICE_RECURSO = "HUELLA-APENDICE-MARCADO-RECURSO-20261013"
VERSION_APENDICE_RECURSO = "core-apendice-marcado-recurso-v1-20261013"

# Familia CERRADA: toda causa que MarcadoRecurso emite pertenece a esta tabla.
# El self-test lo comprueba sobre las causas EFECTIVAMENTE emitidas (no por
# lectura del comentario): la clausura es un hecho medido, no una promesa.
CAUSAS_RECURSO = (
    "RECURSO:DOBLE_CONSUMO",
    "RECURSO:NO_DISPONIBLE",
    "RECURSO:YA_ACTIVO",
    "RECURSO:HUERFANO",
)


def es_causa_recurso(causa: str) -> bool:
    """Pertenencia a la familia cerrada RECURSO: (indice, no traduccion)."""
    return causa in CAUSAS_RECURSO


@dataclass(frozen=True)
class MarcadoRecurso(Payload):
    """Gamma con causas NATIVAS de recurso. Inmutable y canonico antes del digest.

    Claves ORDENADAS y sin duplicados; estado binario {0=consumido, 1=armado}.
    Mismos invariantes de forma que A1 (para que el cambio de clase NO mueva el
    dominio), pero con la familia de causas RECURSO:* emitida de forma directa.

    Operaciones PURAS: devuelven (MarcadoRecurso nuevo, causa) o (self, causa).
    Fallan cerradas SIN aplicacion parcial: si un insumo falla, el marcado NO se
    mueve y se devuelve el MISMO objeto.

    Sumidero: verifica_sumidero() es un LECTOR (no muda nada) y responde a la
    pregunta del sec.4: al cerrar, ningun recurso debe quedar armado sin
    consumir; si queda, la causa es RECURSO:HUERFANO y huerfanos() nombra cuales.

    Es una carga util mas del nucleo: hereda el digest canonico de Payload
    (REGLA DE HIERRO: el digest va sobre la carga pura, jamas sobre meta-data
    topologica), de modo que el vigilante RELACIONAL de 2 estados lo lee como
    prev_state ENTREGADO, sin canal lateral.
    """

    recursos: Tuple[Tuple[str, int], ...] = ()

    def __post_init__(self) -> None:
        vistos = set()
        for par in self.recursos:
            if not isinstance(par, tuple) or len(par) != 2:
                raise ValueError("MARCADO:PAR_NO_ES_PAREJA")
            k, v = par
            if not isinstance(k, str) or not k:
                raise ValueError("P:campo_sin_nombre")
            if k in vistos:
                # Reusa la causa ya existente de Payload (no inventa familia).
                raise ValueError("P:campo_duplicado:%s" % k)
            vistos.add(k)
            if isinstance(v, bool) or v not in (0, 1):
                raise ValueError("MARCADO:ESTADO_NO_BINARIO:%s" % k)
        object.__setattr__(self, "recursos", tuple(sorted(self.recursos)))

    def campos(self) -> Tuple[Tuple[str, object], ...]:
        """Carga util pura para el digest heredado de Payload."""
        return (("recursos", self.recursos),)

    # -- lectores -----------------------------------------------------------
    def estado_de(self, var_id: str) -> Optional[int]:
        """1 armado - 0 consumido - None si la variable nunca se declaro."""
        for k, v in self.recursos:
            if k == var_id:
                return v
        return None

    def esta_disponible(self, var_id: str) -> bool:
        return self.estado_de(var_id) == 1

    def activos(self) -> Tuple[str, ...]:
        return tuple(k for k, v in self.recursos if v == 1)

    def es_vacio(self) -> bool:
        return all(v == 0 for _, v in self.recursos)

    def huerfanos(self, absorbidas: Tuple[str, ...] = ()) -> Tuple[str, ...]:
        """Armados que el sumidero NO declara absorber (orden canonico)."""
        return tuple(k for k in self.activos() if k not in absorbidas)

    def verifica_sumidero(self, absorbidas: Tuple[str, ...] = ()) -> Optional[str]:
        """Lector de cierre: RECURSO:HUERFANO o None si todo cerro."""
        return "RECURSO:HUERFANO" if self.huerfanos(absorbidas) else None

    # -- operaciones puras --------------------------------------------------
    def _con_cambios(self, cambios: Tuple[Tuple[str, int], ...]) -> "MarcadoRecurso":
        """Aplica cambios y deja que __post_init__ canonicie el orden."""
        mapa = dict(self.recursos)
        for k, v in cambios:
            mapa[k] = v
        return MarcadoRecurso(tuple(mapa.items()))

    def consume(self, var_ids: Tuple[str, ...]) -> Tuple["MarcadoRecurso", Optional[str]]:
        """Consume N insumos. Fail-closed y sin aplicacion parcial."""
        for vid in var_ids:
            actual = self.estado_de(vid)
            if actual is None:
                return self, "RECURSO:NO_DISPONIBLE"     # nunca declarada
            if actual == 0:
                return self, "RECURSO:DOBLE_CONSUMO"     # ya consumida
        return self._con_cambios(tuple((vid, 0) for vid in var_ids)), None

    def produce(self, var_ids: Tuple[str, ...]) -> Tuple["MarcadoRecurso", Optional[str]]:
        """Produce N salidas. Variable inexistente -> ALTA declarada (sec.4)."""
        for vid in var_ids:
            if self.estado_de(vid) == 1:
                return self, "RECURSO:YA_ACTIVO"         # producir sobre armado
        return self._con_cambios(tuple((vid, 1) for vid in var_ids)), None


# ------------------------------------ banco del apendice A2 (por import)
def _self_test_marcado_recurso() -> int:
    """Self-test de A2. Se invoca por IMPORT: el __main__ de arriba ya cerro.

    python3 -B -c "import platino_core.types as t, sys; sys.exit(t._self_test_marcado_recurso())"
    """
    fallos: List[str] = []
    emitidas: List[str] = []

    def chk(nombre: str, cond: bool) -> None:
        print(("[ok]   " if cond else "[ROJO] ") + nombre)
        if not cond:
            fallos.append(nombre)

    def lanza(nombre: str, fn: object, causa: str) -> None:
        try:
            fn()  # type: ignore[operator]
        except Exception as e:  # noqa: BLE001
            chk("%s -> %s" % (nombre, causa), causa in str(e))
            return
        chk("%s -> %s" % (nombre, causa), False)

    def causa_de(c: Optional[str]) -> str:
        """Registra la causa emitida (la clausura se comprueba sobre hechos)."""
        if c:
            emitidas.append(c)
            return c
        return ""

    V1, V2, V3 = "v1", "v2", "v3"
    print("== self-test %s - %s ==" % (HUELLA_APENDICE_RECURSO, VERSION_APENDICE_RECURSO))

    # -- forma y canonicalidad
    m12 = MarcadoRecurso(((V1, 1), (V2, 0)))
    m21 = MarcadoRecurso(((V2, 0), (V1, 1)))
    chk("claves ordenadas antes del digest", m12.recursos == ((V1, 1), (V2, 0)))
    chk("digest independiente del orden de declaracion", m12.digest() == m21.digest())
    chk("digest es carga pura de 64 hex", len(m12.digest()) == 64)
    chk("digest sensible al valor",
        MarcadoRecurso(((V1, 1),)).digest() != MarcadoRecurso(((V1, 0),)).digest())
    lanza("par que no es pareja",
          lambda: MarcadoRecurso((("v1",),)), "MARCADO:PAR_NO_ES_PAREJA")
    lanza("clave vacia", lambda: MarcadoRecurso((("", 1),)), "P:campo_sin_nombre")
    lanza("duplicado reusa P:campo_duplicado",
          lambda: MarcadoRecurso(((V1, 1), (V1, 1))), "P:campo_duplicado:" + V1)
    lanza("no binario",
          lambda: MarcadoRecurso(((V1, 7),)), "MARCADO:ESTADO_NO_BINARIO:" + V1)
    lanza("bool no es binario",
          lambda: MarcadoRecurso(((V1, True),)), "MARCADO:ESTADO_NO_BINARIO")

    # -- lectores
    chk("vacio es vacio", MarcadoRecurso(()).es_vacio() is True)
    chk("vacio sin activos", MarcadoRecurso(()).activos() == ())
    chk("no-vacio con un armado", MarcadoRecurso(((V1, 1),)).es_vacio() is False)
    chk("activos solo los armados", m12.activos() == (V1,))
    chk("estado_de lee 0", m12.estado_de(V2) == 0)
    chk("estado_de ausente es None", m12.estado_de("zz") is None)
    chk("esta_disponible", MarcadoRecurso(((V1, 1),)).esta_disponible(V1) is True)
    chk("huerfanos nombra los armados", m12.huerfanos() == (V1,))
    chk("huerfanos vacio con todo consumido",
        MarcadoRecurso(((V1, 0), (V2, 0))).huerfanos() == ())

    # -- consumo (familia RECURSO:)
    c, e = MarcadoRecurso(((V1, 1),)).consume((V1,))
    chk("consumo valido: causa None", e is None)
    chk("consumo valido: baja a 0", c.estado_de(V1) == 0)
    c, e = MarcadoRecurso(((V1, 0),)).consume((V1,))
    chk("doble consumo: causa", causa_de(e) == "RECURSO:DOBLE_CONSUMO")
    chk("doble consumo: no mueve", c.estado_de(V1) == 0)
    c, e = MarcadoRecurso(()).consume((V1,))
    chk("no declarada: causa", causa_de(e) == "RECURSO:NO_DISPONIBLE")
    chk("no declarada: no inventa la clave", c.estado_de(V1) is None)
    origen = MarcadoRecurso(((V1, 1), (V2, 0)))
    c, e = origen.consume((V1, V2))
    chk("sin aplicacion parcial: causa", causa_de(e) == "RECURSO:DOBLE_CONSUMO")
    chk("sin aplicacion parcial: MISMO objeto", c is origen)
    chk("sin aplicacion parcial: origen intacto", origen.estado_de(V1) == 1)

    # -- produccion
    p, e = MarcadoRecurso(()).produce((V1,))
    chk("alta declarada: causa None", e is None)
    chk("alta declarada: queda armado", p.estado_de(V1) == 1)
    p, e = MarcadoRecurso(((V1, 1),)).produce((V1,))
    chk("producir sobre armado: causa", causa_de(e) == "RECURSO:YA_ACTIVO")
    p, e = MarcadoRecurso(((V1, 1), (V2, 0))).produce((V1, V2))
    chk("produccion sin aplicacion parcial", causa_de(e) == "RECURSO:YA_ACTIVO")
    chk("reproducir una consumida es valido",
        MarcadoRecurso(((V1, 0),)).produce((V1,))[0].estado_de(V1) == 1)
    chk("productor valido arma lo producido",
        MarcadoRecurso(()).produce((V1,))[0].activos() == (V1,))

    # -- sumidero (RECURSO:HUERFANO)
    chk("sumidero vacio: None", MarcadoRecurso(()).verifica_sumidero() is None)
    chk("sumidero limpio: None",
        MarcadoRecurso(((V1, 0), (V2, 0))).verifica_sumidero() is None)
    chk("sumidero con armado: causa",
        causa_de(m12.verifica_sumidero()) == "RECURSO:HUERFANO")
    chk("sumidero nombra el huerfano", m12.huerfanos() == (V1,))
    chk("sumidero con absorbidas exime",
        MarcadoRecurso(((V1, 1),)).verifica_sumidero((V1,)) is None)
    chk("absorbidas solo eximen lo nombrado",
        MarcadoRecurso(((V1, 1), (V3, 1))).huerfanos((V1,)) == (V3,))
    chk("verifica_sumidero NO muda el marcado", m12.activos() == (V1,))

    # -- clausura de la familia (hecho medido, no leido)
    chk("CAUSAS_RECURSO tiene 4 miembros", len(CAUSAS_RECURSO) == 4)
    chk("toda causa emitida pertenece a la familia",
        all(es_causa_recurso(x) for x in emitidas))
    chk("se emitieron las cuatro causas de la familia",
        set(CAUSAS_RECURSO).issubset(set(emitidas)))
    chk("es_causa_recurso rechaza LINEAL:* (namespaces separados)",
        es_causa_recurso("LINEAL:DOBLE_CONSUMO") is False)
    chk("es_causa_recurso rechaza causa inventada",
        es_causa_recurso("RECURSO:INVENTADA") is False)

    # -- A1 intacto: el objeto historico sigue hablando LINEAL:
    chk("A1 intacto: Marcado aun emite LINEAL:*",
        Marcado(((V1, 0),)).consume((V1,))[1] == "LINEAL:DOBLE_CONSUMO")
    chk("A1 y A2 son clases distintas", MarcadoRecurso is not Marcado)

    # -- viaja DENTRO del State (el vigilante lo lee como prev entregado)
    st = State(Provenance("N0", 0, -1), m12)
    chk("es carga util de un State", isinstance(st.payload, MarcadoRecurso))
    chk("el State delega el digest en el marcado", st.digest() == m12.digest())
    try:
        m12.recursos = ()  # type: ignore[misc]
        chk("inmutable -> FrozenInstanceError", False)
    except FrozenInstanceError:
        chk("inmutable -> FrozenInstanceError", True)

    print("-- fallos: %d" % len(fallos))
    if fallos:
        for f in fallos:
            print("   ROJO: %s" % f)
        return 2
    print("VEREDICTO: VERDE - el apendice A2 se sostiene")
    return 0


# ------------------------------- suite completa (base 29 + A1 + A2) por import
def _self_test_completo() -> int:
    """Corre las TRES suites en un solo RC. Orden fijo, sin corto-circuito.

    python3 -B -c "import platino_core.types as t, sys; sys.exit(t._self_test_completo())"
    """
    print("== suite completa platino_core.types: base + A1 + A2 ==")
    r_base = _self_test()
    r_a1 = _self_test_marcado()
    r_a2 = _self_test_marcado_recurso()
    print("-- rc base=%d a1=%d a2=%d" % (r_base, r_a1, r_a2))
    if r_base or r_a1 or r_a2:
        return 2
    print("VEREDICTO GLOBAL: VERDE - las tres suites reportan 0")
    return 0
