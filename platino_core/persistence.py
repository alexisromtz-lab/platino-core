#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""platino_core/persistence.py — ADAPTADOR de la PERSISTENCIA CAUSAL (Estrato 2) del
agente de platino-labs.

HUELLA-CORE-PERSISTENCE-CAUSAL-20261014

VERSION: core-persistence-causal-v1-20261014
NAMESPACE: platino_core.persistence (PEP 420; platino_core/ no lleva __init__.py)

OBJETO. Materializa el Estrato 2 de la memoria del agente: el registro causal
episodico INMUTABLE, content-addressed y Merkle. El defecto que mide su banco
must-fail (verbatim del dictamen) es: "el defecto del almacen no es el texto
recuperado, es el ORDEN CAUSAL PERDIDO EN EL DUMP."

QUE ES Y QUE NO ES
  - Es el ADAPTADOR: el 3er paso del orden ratificado
    (esquema canonico inmutable -> banco must-fail -> adaptador que lo
    satisfaga).
  - NO es el banco. El metro vive en
    sim/banco_must_fail_persistencia_causal_20261014.py y NO se importa desde
    aqui: la direccion del import es core <- sim, jamas core -> sim. platino_core/
    queda CIEGO al caso de uso; esa ceguera es la que lo hace reutilizable.
  - NO toca platino_core/types.py ni platino_core/engine.py (pines F6 del banco:
    44adb84993c9c99957c40d9f481e88929ae04ba0 / faf4e33131c2df2bf5d235c1435e61a02043d981).

PARIDAD CON LA ESPECIFICACION (clausula iii del contrato congelado).
  Las firmas binarias canonicas de este modulo son IDENTICAS a las de la
  referencia ejecutable interna (SpecPersistencia): misma primitiva H(), mismos
  prefijos de dominio, mismo documento de contenedor (clausula C-1), mismo
  orden de serializacion (sort_keys=True, separators=(",",":")), misma escalera
  de gates y las MISMAS causas tipadas. La paridad se CERTIFICA aparte, con una
  sonda externa de doble brazo byte a byte provista de control negativo que
  PUEDE diferir (A5): sim/sonda_paridad_persistencia_20261014.py.

DIVERGENCIAS DECLARADAS DEL ADAPTADOR (medidas; se declaran, no se adjudican)
 A1  FIRMA (D5/D6 del banco). El dictamen nombraba `serializar(registro)` y
     `promover(cache_bytes, id_nodo, registro)`. El objeto persistido es el PAR
     (indice canonico, CAS de cargas): el Estrato 2 guarda REFERENCIAS
     (payload_digest), no cargas. Se sigue la forma OPERATIVA de la
     especificacion (D5: `serializar(almacen)`) y el nivel de motor viaja como
     argumento del LECTOR (D6: `rehidratar(blob, motor_esperado)`).
 A2  CIEGURA AL CASO. El registro de clases de carga es INYECTABLE
     (`registrar_clase`): este modulo no conoce MemoriaCarga ni ningun campo
     concreto. `de_documento` NO lleva el caso especial "recursos" de la
     especificacion; la conversion a tuplas la hace el `desde_campos` del
     cliente. La serializacion resultante es byte-identica (medido en la sonda).
 A3  `promover` publica `x` por `getattr(carga, "x", None)` en vez de
     `isinstance(carga, MemoriaCarga)`; sobre las cargas del banco el resultado
     es identico (medido en la sonda).
 A4  La guarda del vacio emite la causa del INSTRUMENTO (`BANCO:REGISTRO_VACIO`),
     espejo exacto de la especificacion: aqui manda la paridad de causas, no la
     estetica del namespace.
 A5  RESIDUO MEDIDO DEL METRO (no de este objeto). El brazo diferencial del
     banco ratificado comprueba PRESENCIA e INTERFAZ del modulo
     (`cargar_objeto`, l.972-993) pero NO ejerce sus cuerpos: el identificador
     `obj` vive solo en l.1004-1005, y el RC 41 que la tabla del banco promete
     (`B_DIVERGENCIA`, definido en l.151) no se levanta en ninguna rama. Un
     RC 0 del brazo 2 certifica "el modulo existe con sus 4 nombres + el banco
     del spec esta verde", NO la paridad de los cuerpos. Esa mitad la cierra la
     sonda externa (doble brazo + control negativo). Se DECLARA; el banco no se
     repara sin orden.

ERRATA E1 (20261014) — HUELLA-ERRATA-CORE-PERSISTENCE-E1-20261014
  El PRIMER self-test de este modulo salio ROJO con 2 fallos y los DOS eran del
  instrumento, no del objeto. Las dos aserciones daban por hecho que los nodos
  1 y 2 compartian payload (mismo x=21000) y esperaban CAS=3 cargas y
  `len({payload_digest de 1,2,3}) == 2`. Medido: los cuatro pasos traen payload
  DISTINTO (N0 lleva `recursos` de 2 pares · N1 lleva rb=1,rc=1 · N2 lleva
  ra=1,rd=1 · N3 lleva 5 recursos) ⇒ CAS=4 con 4 digests unicos, y los digests
  de {1,2,3} son 3. Las dos aserciones se sustituyen por comprobaciones que SI
  pueden diferir: CAS=4 con 4 digests unicos, y el par d1 != d2 CON x1 == x2
  (el digest cubre el payload entero y no el campo x; un juez que mirara solo x
  seria ciego a esa diferencia).
  REGLA QUE SE REGISTRA: una asercion cuya expectativa no se midio antes de
  escribirla es un ROTULO, no un gate; el verde solo vale cuando la asercion
  PODIA enrojecer. Misma familia que "una salida que no puede diferir no es
  evidencia", un piso arriba: aqui el que no podia diferir era el EXPECTED.
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Tuple

from platino_core.types import Payload, Provenance, State

HUELLA = "HUELLA-CORE-PERSISTENCE-CAUSAL-20261014"
VERSION = "core-persistence-causal-v1-20261014"

# --- prefijos de dominio del digest de registro (PARIDAD: idem especificacion)
P_NODO = "NODO-CANON-V1"
P_SELLO = "SELLO-CANON-V1"
P_GAMMA = "GAMMA-CANON-V1"
KIND_JOIN = "JOIN-N"

# --- niveles de motor (D4: NIVEL declarado, no hash crudo de build) --------
MOTOR_V1 = "core-v1-20261013"
MOTOR_V2 = "core-v2-20261013"
MOTOR_LEVEL = MOTOR_V1

# --- escalera de gates (ORDEN DECLARADO; primer fallo gana) ----------------
GATE_VACIO = 0
GATE_MOTOR = 1
GATE_PRECEDENCIA = 2
GATE_ORDEN = 3
GATE_DIGEST = 4
GATE_NODO = 5
GATE_CASCADA = 6
GATE_SELLO = 7

# --- familias de causa (namespace MEMORIA:, COMPARTIDO con el banco) -------
C_PRECEDENCIA = "MEMORIA:PRECEDENCIA_ROTA"
C_ORDEN = "MEMORIA:ORDEN_INVALIDO"
C_DIGEST = "MEMORIA:DIGEST_CORRUPTO"
C_MOTOR = "MEMORIA:MOTOR_INCOMPATIBLE"
C_CASCADA = "MEMORIA:MUTACION_DETECTADA"
C_OK = ""  # el caso positivo no emite causa

# La vacuidad es causa del INSTRUMENTO en la especificacion; se espeja (A4).
B_VACIO = "BANCO:REGISTRO_VACIO"


# ============================================================== la primitiva
def H(partes: Tuple[Any, ...]) -> str:
    """sha256 sobre JSON canonico. Misma familia que Payload.digest().

    Ruta de REGISTRO: partes POSICIONALES (sin claves) -> el orden canonico lo
    impone la construccion (sorted).
    """
    blob = json.dumps(list(partes), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def H_payload(payload: Payload) -> str:
    """Reimplementacion exacta del digest de Payload (platino_core/types.py)."""
    pares = sorted(payload.campos(), key=lambda kv: kv[0])
    blob = json.dumps([list(p) for p in pares], ensure_ascii=False,
                      separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# ================================================================= el error
class MemoriaError(Exception):
    """Fallo TIPADO de la escalera: la causa ES el dato que el banco aserta."""

    def __init__(self, causa: str, nodo: int, gate: int, detalle: str) -> None:
        super().__init__("%s nodo=%d gate=%d %s" % (causa, nodo, gate, detalle))
        self.causa = causa
        self.nodo = nodo
        self.gate = gate
        self.detalle = detalle


# ==================================================== Estrato 2 (el esquema)
@dataclass(frozen=True)
class NodoMemoria:
    """Nodo del registro causal. Merkle: el digest del padre esta CITADO."""

    id_nodo: int
    padres: Tuple[int, ...]
    padres_digest: Tuple[str, ...]
    kind: str
    payload_digest: str
    gamma_digest: str
    nodo_digest: str


@dataclass(frozen=True)
class RegistroCausalDAG:
    nodos: Tuple[NodoMemoria, ...]
    sello: str
    motor_schema: str


@dataclass(frozen=True)
class Carga:
    digest: str
    clase: str
    campos: Tuple[Tuple[str, Any], ...]


@dataclass(frozen=True)
class Almacen:
    """El objeto persistido (D5): el indice canonico MAS el CAS de cargas."""

    registro: RegistroCausalDAG
    cargas: Tuple[Carga, ...]


@dataclass(frozen=True)
class PunteroMemoria:
    """La cache: SOLO punteros. Sin `payload`, sin `texto`: la fuga es
    estructuralmente imposible (un campo que no existe no puede fugarse)."""

    prov_id: int
    digest_esperado: str


# ======================================== el registro de clases (inyectable)
CLASES: Dict[str, Any] = {}


def registrar_clase(cls: Any) -> None:
    """Registra una clase de carga (subclase de Payload) por su __name__.

    El nucleo queda CIEGO al caso: el cliente es quien declara que sabe
    reconstruir sus cargas desde `campos()`. Sin registro, una carga de clase
    desconocida devuelve MEMORIA:DIGEST_CORRUPTO (misma causa que la
    especificacion para una clase desconocida).
    """
    CLASES[cls.__name__] = cls


def reconstruir(c: Carga) -> Payload:
    cls = CLASES.get(c.clase)
    if cls is None:
        raise MemoriaError(C_DIGEST, -1, GATE_DIGEST, "clase desconocida %r" % c.clase)
    return cls.desde_campos(c.campos)


# ============================================================== construccion
def construir_almacen(
    pasos: List[Tuple[str, Tuple[int, ...], Payload]], motor_schema: str
) -> Almacen:
    """pasos = [(kind, padres, carga)] en orden de id_nodo. Merkle de abajo arriba."""
    nodos: List[NodoMemoria] = []
    for k, (kind, padres, carga) in enumerate(pasos):
        padres = tuple(sorted(padres))
        for p in padres:
            if not (0 <= p < k):
                raise MemoriaError(C_ORDEN, k, GATE_ORDEN,
                                   "construccion: p=%d fuera de rango (k=%d)" % (p, k))
        padres_digest = tuple(nodos[p].nodo_digest for p in padres)
        pd = carga.digest()
        gd = H((P_GAMMA, pd))
        nd = H((P_NODO, k, kind, pd, gd, list(padres_digest)))
        nodos.append(NodoMemoria(k, padres, padres_digest, kind, pd, gd, nd))
    sello = H((P_SELLO, [n.nodo_digest for n in nodos]))
    # el CAS: una carga por digest distinto, ordenado por digest (clausula C-1)
    cargas = tuple(
        Carga(c.digest(), type(c).__name__, c.campos())
        for c in sorted({p[2] for p in pasos}, key=lambda c: c.digest())
    )
    return Almacen(RegistroCausalDAG(tuple(nodos), sello, motor_schema), cargas)


# ============================================ la escalera (el metro del objeto)
def guarda_vacio(reg: RegistroCausalDAG) -> None:
    """VACUIDAD PRIMERO: sin objeto no hay identidad que valga.

    (NOK + NMAL == NLINEAS se satisface sola con 0 + 0 == 0: verde falso.)
    """
    if len(reg.nodos) < 1 or not reg.sello:
        raise MemoriaError(B_VACIO, -1, GATE_VACIO,
                           "len(nodos)=%d sello=%r" % (len(reg.nodos), reg.sello))


def verificar(alm: Almacen, motor_esperado: str) -> None:
    """Escalera de ORDEN DECLARADO. Cada familia de must-fail aisla UN gate."""
    reg = alm.registro
    guarda_vacio(reg)

    # GATE_MOTOR
    if reg.motor_schema != motor_esperado:
        raise MemoriaError(C_MOTOR, -1, GATE_MOTOR,
                           "motor=%r esperado=%r" % (reg.motor_schema, motor_esperado))

    nodos = reg.nodos
    ids = {n.id_nodo for n in nodos}
    por_id = {n.id_nodo: n for n in nodos}
    cargas = {c.digest: c for c in alm.cargas}

    # GATE_PRECEDENCIA (padre ausente O aridad colapsada)
    for n in nodos:
        if len(n.padres) != len(n.padres_digest):
            raise MemoriaError(C_PRECEDENCIA, n.id_nodo, GATE_PRECEDENCIA,
                               "len(padres)=%d != len(padres_digest)=%d"
                               % (len(n.padres), len(n.padres_digest)))
        if n.kind.startswith(KIND_JOIN) and len(n.padres) < 2:
            raise MemoriaError(C_PRECEDENCIA, n.id_nodo, GATE_PRECEDENCIA,
                               "aridad colapsada: kind=%s padres=%s"
                               % (n.kind, list(n.padres)))
        for p in n.padres:
            if p not in ids:
                raise MemoriaError(C_PRECEDENCIA, n.id_nodo, GATE_PRECEDENCIA,
                                   "padre AUSENTE id=%d" % p)

    # GATE_ORDEN (p >= k)
    for n in nodos:
        for p in n.padres:
            if p >= n.id_nodo:
                raise MemoriaError(C_ORDEN, n.id_nodo, GATE_ORDEN,
                                   "p=%d >= k=%d" % (p, n.id_nodo))

    # GATE_DIGEST (la carga no cuadra con su digest declarado)
    for n in nodos:
        c = cargas.get(n.payload_digest)
        if c is None:
            raise MemoriaError(C_DIGEST, n.id_nodo, GATE_DIGEST,
                               "carga AUSENTE para payload_digest=%s" % n.payload_digest)
        carga = reconstruir(c)
        if carga.digest() != n.payload_digest:
            raise MemoriaError(C_DIGEST, n.id_nodo, GATE_DIGEST,
                               "H(carga)=%s != payload_digest=%s"
                               % (carga.digest(), n.payload_digest))
        if H((P_GAMMA, n.payload_digest)) != n.gamma_digest:
            raise MemoriaError(C_DIGEST, n.id_nodo, GATE_DIGEST, "gamma_digest no recomputa")

    # GATE_NODO (consistencia del propio nodo: 2a forma de DIGEST_CORRUPTO)
    for n in nodos:
        nd = H((P_NODO, n.id_nodo, n.kind, n.payload_digest, n.gamma_digest,
                list(n.padres_digest)))
        if nd != n.nodo_digest:
            raise MemoriaError(C_DIGEST, n.id_nodo, GATE_NODO,
                               "H(nodo)=%s != nodo_digest=%s" % (nd, n.nodo_digest))

    # GATE_CASCADA (un ancestro muto y su digest fue RECOMPUTADO; el hijo
    # todavia CITA el viejo -> la cascada es la unica senal)
    for n in nodos:
        for i, p in enumerate(n.padres):
            esperado = por_id[p].nodo_digest
            if n.padres_digest[i] != esperado:
                raise MemoriaError(C_CASCADA, n.id_nodo, GATE_CASCADA,
                                   "cita padre %d: %s != nodo_digest actual %s"
                                   % (p, n.padres_digest[i], esperado))

    # GATE_SELLO
    sello = H((P_SELLO, [por_id[k].nodo_digest for k in sorted(ids)]))
    if sello != reg.sello:
        raise MemoriaError(C_DIGEST, -1, GATE_SELLO,
                           "sello=%s != recomputado=%s" % (reg.sello, sello))


# ================================================== el contenedor (clausula C-1)
def documento(alm: Almacen) -> dict:
    reg = alm.registro
    return {
        "motor_schema": reg.motor_schema,
        "sello": reg.sello,
        "nodos": [
            {
                "id_nodo": n.id_nodo,
                "padres": list(n.padres),
                "padres_digest": list(n.padres_digest),
                "kind": n.kind,
                "payload_digest": n.payload_digest,
                "gamma_digest": n.gamma_digest,
                "nodo_digest": n.nodo_digest,
            }
            for n in reg.nodos
        ],
        "payloads": {
            c.digest: {"clase": c.clase, "campos": [list(p) for p in c.campos]}
            for c in alm.cargas
        },
    }


def de_documento(doc: dict) -> Almacen:
    nodos = tuple(
        NodoMemoria(
            int(d["id_nodo"]),
            tuple(int(p) for p in d["padres"]),
            tuple(str(s) for s in d["padres_digest"]),
            str(d["kind"]),
            str(d["payload_digest"]),
            str(d["gamma_digest"]),
            str(d["nodo_digest"]),
        )
        for d in doc["nodos"]
    )
    cargas = tuple(
        Carga(str(dig), str(v["clase"]), tuple((str(k), vv) for k, vv in v["campos"]))
        for dig, v in sorted(doc["payloads"].items())
    )
    return Almacen(RegistroCausalDAG(nodos, str(doc["sello"]), str(doc["motor_schema"])),
                   cargas)


def _bytes(doc: dict) -> bytes:
    return json.dumps(doc, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


# ======================================================== el adaptador (la API)
def serializar(alm: Almacen) -> bytes:
    """El indice canonico MAS el CAS de cargas -> bytes canonicos (clausula C-1).

    Firmas binarias: mismas que la especificacion (D5). El objeto es el PAR
    (registro, cargas): el Estrato 2 guarda REFERENCIAS, no cargas sueltas.
    """
    return _bytes(documento(alm))


def rehidratar(blob: bytes, motor_esperado: str = MOTOR_LEVEL) -> Almacen:
    """bytes canonicos -> Almacen, con la escalera completa corriendo.

    El NIVEL de motor esperado es argumento del LECTOR (D6): comparar artefacto
    contra artefacto seria siempre verde.
    """
    alm = de_documento(json.loads(blob.decode("utf-8")))
    verificar(alm, motor_esperado)
    return alm


def cache(reg: RegistroCausalDAG) -> bytes:
    """SOLO punteros (imposibilidad por construccion, clausula iii).

    Cada entrada es [id_nodo, payload_digest]: no hay campo `payload` ni
    `texto`, y tampoco se emite ningun dato del contenido.
    """
    doc = [[n.id_nodo, n.payload_digest] for n in reg.nodos]
    return _bytes(doc)


def promover(alm: Almacen, cache: bytes, id_nodo: int) -> Tuple[State, dict]:
    """Guardian: carga por id_nodo -> verifica digest -> devuelve el Estado.

    La ARIDAD no es representable en Provenance v1: se declara, no se imputa.
    El 3er paso (validez contra el CORTE ACTIVO) es residuo declarado (D7): es
    objeto del banco de consolidacion (Estrato 3).
    """
    tabla = {int(p[0]): str(p[1]) for p in json.loads(cache.decode("utf-8"))}
    if id_nodo not in tabla:
        raise MemoriaError(C_PRECEDENCIA, id_nodo, GATE_PRECEDENCIA,
                           "puntero ausente en la cache")
    esperado = tabla[id_nodo]
    nodo = next((n for n in alm.registro.nodos if n.id_nodo == id_nodo), None)
    if nodo is None:
        raise MemoriaError(C_PRECEDENCIA, id_nodo, GATE_PRECEDENCIA,
                           "id_nodo ausente del registro")
    if nodo.payload_digest != esperado:
        raise MemoriaError(C_DIGEST, id_nodo, GATE_DIGEST,
                           "puntero=%s != registro=%s" % (esperado, nodo.payload_digest))
    c = next((c for c in alm.cargas if c.digest == esperado), None)
    if c is None:
        raise MemoriaError(C_DIGEST, id_nodo, GATE_DIGEST, "carga ausente en el CAS")
    carga = reconstruir(c)
    if carga.digest() != esperado:
        raise MemoriaError(C_DIGEST, id_nodo, GATE_DIGEST, "digest no recomputa")
    source = nodo.padres[0] if nodo.padres else -1
    estado = State(Provenance(nodo.kind, id_nodo, source), carga)
    info = {
        "id_nodo": id_nodo,
        "kind": nodo.kind,
        "padres": list(nodo.padres),
        "aridad": len(nodo.padres),
        "aridad_representable": len(nodo.padres) <= 1,
        "digest": estado.digest(),
        "x": getattr(carga, "x", None),   # A3: ciego al caso
    }
    return estado, info


# ================================================================= self-test
@dataclass(frozen=True)
class _CargaDemo(Payload):
    """Carga DEMO del self-test: el nucleo no conoce ninguna carga real."""

    recursos: Tuple[Tuple[str, int], ...] = ()
    x: int = 0

    def campos(self) -> Tuple[Tuple[str, Any], ...]:
        return (("recursos", tuple(sorted(self.recursos))), ("x", self.x))

    @staticmethod
    def desde_campos(pares: Tuple[Tuple[str, Any], ...]) -> "_CargaDemo":
        kw: Dict[str, Any] = {}
        for k, v in pares:
            kw[k] = tuple(tuple(p) for p in v) if k == "recursos" else v
        return _CargaDemo(**kw)


def _self_test() -> int:
    """Autotest del ADAPTADOR (no es el banco).

    Comprueba que el objeto hace lo que dice: round-trip, ceguera de la cache,
    promocion cruzada cache<->CAS<->Estado, causa tipada y guarda del vacio.
    Toda comprobacion PUEDE diferir (no hay `x == x`).
    """
    fallos = 0

    def chk(nombre: str, cond: bool, detalle: str = "") -> None:
        nonlocal fallos
        if not cond:
            fallos += 1
        print("  [%s] %s%s" % ("ok" if cond else "ROJO", nombre,
                               (" :: " + detalle) if detalle else ""))

    registrar_clase(_CargaDemo)
    pasos = [
        ("N0", (), _CargaDemo((("ra", 1), ("rb", 1)), 0)),
        ("N1", (0,), _CargaDemo((("ra", 0), ("rb", 1), ("rc", 1)), 21000)),
        ("N2", (0,), _CargaDemo((("ra", 1), ("rb", 0), ("rd", 1)), 21000)),
        (KIND_JOIN + "3", (1, 2),
         _CargaDemo((("ra", 0), ("rb", 0), ("rc", 0), ("rd", 0), ("re", 1)), 42000)),
    ]
    alm = construir_almacen(pasos, MOTOR_LEVEL)
    blob = serializar(alm)
    chk("serializar devuelve bytes", isinstance(blob, bytes), "%d B" % len(blob))

    # 1. ROUND-TRIP byte a byte
    alm2 = rehidratar(blob, MOTOR_LEVEL)
    chk("round-trip byte-identico", serializar(alm2) == blob,
        "sha=%s" % hashlib.sha256(blob).hexdigest()[:16])
    chk("sello preservado", alm2.registro.sello == alm.registro.sello)
    # E1: el CAS se MIDE, no se supone. Los 4 pasos traen payload distinto
    # (N0 2 recursos vs N1/N2 3 vs N3 5) ⇒ 4 cargas y 4 digests unicos.
    chk("CAS = 4 cargas distintas (una por payload)",
        len(alm2.cargas) == 4 and len({c.digest for c in alm2.cargas}) == 4,
        str(len(alm2.cargas)))

    # 2. CEGURA DE LA CACHE (el datum NO viaja)
    pun = cache(alm.registro)
    s = pun.decode("utf-8")
    chk("cache sin el datum 42000", "42000" not in s)
    chk("cache sin el datum 21000", "21000" not in s)
    chk("cache sin nombres de campo", "recursos" not in s)
    chk("cache = 4 punteros", len(json.loads(s)) == 4, s[:60] + "...")

    # 3. PROMOCION: cruce cache <-> CAS <-> Estado (no `x == x`)
    estado3, info3 = promover(alm, pun, 3)
    tabla = {int(p[0]): str(p[1]) for p in json.loads(pun.decode("utf-8"))}
    chk("promover(3) digest == puntero de la cache", estado3.digest() == tabla[3])
    chk("promover(3) datum de oro x=42000", info3["x"] == 42000, repr(info3["x"]))
    chk("promover(3) aridad 2 (join real)", info3["aridad"] == 2)
    # E1: la comprobacion viva NO es una aritmetica supuesta sobre cuantos
    # digests hay, sino que el digest cubre el payload ENTERO y no el campo x:
    # los nodos 1 y 2 llevan el MISMO x (21000) y digest DISTINTO.
    d1 = alm.registro.nodos[1].payload_digest
    d2 = alm.registro.nodos[2].payload_digest
    chk("digest cubre el payload, no x (x1 == x2 -> digests distintos)",
        d1 != d2 and pasos[1][2].x == pasos[2][2].x,
        "%s vs %s" % (d1[:8], d2[:8]))
    chk("la fusion no comparte digest con sus padres",
        alm.registro.nodos[3].payload_digest not in (d1, d2))

    # 4. CAUSA TIPADA: 1 campo distinto en la carga, payload_digest intacto
    doc = json.loads(blob.decode("utf-8"))
    pd1 = doc["nodos"][1]["payload_digest"]
    for par in doc["payloads"][pd1]["campos"]:
        if par[0] == "x":
            par[1] = par[1] + 1
    try:
        rehidratar(_bytes(doc), MOTOR_LEVEL)
        chk("perturbacion -> causa tipada", False, "no enrojecio")
    except MemoriaError as e:
        chk("perturbacion -> causa tipada", e.causa == C_DIGEST and e.gate == GATE_DIGEST,
            "%s gate=%d nodo=%d" % (e.causa, e.gate, e.nodo))

    # 5. NIVEL DE MOTOR ajeno -> MEMORIA:MOTOR_INCOMPATIBLE
    try:
        rehidratar(blob, MOTOR_V2)
        chk("motor ajeno -> causa tipada", False, "no enrojecio")
    except MemoriaError as e:
        chk("motor ajeno -> causa tipada", e.causa == C_MOTOR and e.gate == GATE_MOTOR,
            "%s gate=%d" % (e.causa, e.gate))

    # 6. GUARDA DEL VACIO ANTES DE TODA IDENTIDAD
    vacio = _bytes({"motor_schema": MOTOR_LEVEL, "sello": "", "nodos": [], "payloads": {}})
    try:
        rehidratar(vacio, MOTOR_LEVEL)
        chk("vacio -> guarda fail-closed", False, "no enrojecio")
    except MemoriaError as e:
        chk("vacio -> guarda fail-closed", e.causa == B_VACIO and e.gate == GATE_VACIO,
            "%s gate=%d" % (e.causa, e.gate))

    print("-- fallos: %d" % fallos)
    print("VEREDICTO_SELF_TEST: %s" % ("VERDE" if fallos == 0 else "ROJO"))
    return fallos


if __name__ == "__main__":
    print("UNIVERSO DECLARADO: self-test de platino_core/persistence.py (%s)" % HUELLA)
    sys.exit(1 if _self_test() else 0)
