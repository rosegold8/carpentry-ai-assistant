"""Línea de comandos del equipo de agentes.

    python scripts/agentes.py simular "armario de 2,4 m con 3 puertas"   # pregunta cada confirmación
    python scripts/agentes.py simular "..." --aprobar-todo                # simulación sin preguntas
    python scripts/agentes.py log lista                                   # INDEX.md
    python scripts/agentes.py log ver <id-trabajo>                        # una conversación .md
    python scripts/agentes.py agentes                                     # fichas y estado
"""

import argparse
import sys

from .confirmacion import ConfirmadorConsola, ConfirmadorGuion
from .configuracion import cargar_configuracion
from .orquestador import Orquestador
from .registro import actualizar_indice, buscar_conversacion
from .schemas import NOMBRES


def _mostrar_plan(plan) -> None:
    print(f"\nPlan (flujo {plan.flujo}):")
    for p in plan.pasos:
        print(f"  {p.n}. {NOMBRES[p.agente]}: {p.objetivo}")


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="agentes", description="Equipo de agentes de Carpintería DecoJerry")
    sub = p.add_subparsers(dest="orden", required=True)

    s = sub.add_parser("simular", help="Atender una petición de punta a punta")
    s.add_argument("peticion")
    s.add_argument("--trabajo", help="ID del trabajo (por defecto T-AAAAMMDD-HHMMSS)")
    s.add_argument("--cliente", default="C-DEMO", help="Alias o ID del cliente")
    s.add_argument("--email", help="Email del cliente (solo se guarda en el expediente, enmascarado en logs)")
    s.add_argument("--telefono")
    grupo = s.add_mutually_exclusive_group()
    grupo.add_argument("--aprobar-todo", action="store_true", help="Responder 'sí' a todas las confirmaciones")
    grupo.add_argument("--denegar-todo", action="store_true", help="Responder 'no' a todas las confirmaciones")

    log = sub.add_parser("log", help="Ver conversaciones registradas")
    log.add_argument("accion", choices=["lista", "ver"])
    log.add_argument("trabajo", nargs="?")

    sub.add_parser("agentes", help="Lista de agentes, estado y ficha")
    args = p.parse_args(argv)
    config = cargar_configuracion()

    if args.orden == "simular":
        if args.aprobar_todo or args.denegar_todo:
            confirmador = ConfirmadorGuion(bool(args.aprobar_todo))
        else:
            confirmador = ConfirmadorConsola()
        cliente = {"id": args.cliente, "alias": args.cliente, "email": args.email, "telefono": args.telefono}
        orq = Orquestador(config, confirmador=confirmador, al_mostrar_plan=_mostrar_plan)
        r = orq.atender(args.peticion, cliente={k: v for k, v in cliente.items() if v}, trabajo_id=args.trabajo)
        print(f"\n=== {r.trabajo_id} · {r.estado} ===\n{r.resumen}")
        print(f"\nLog: {r.log}\nExpediente: {r.expediente}")
        return 0

    if args.orden == "log":
        if args.accion == "lista":
            print(actualizar_indice(config.logs_dir).read_text(encoding="utf-8"))
            return 0
        if not args.trabajo:
            p.error("indica el ID del trabajo: log ver <id>")
        ruta = buscar_conversacion(config.logs_dir, args.trabajo)
        if not ruta:
            print(f"No hay conversación para '{args.trabajo}' en {config.logs_dir}")
            return 1
        print(ruta.read_text(encoding="utf-8"))
        return 0

    orq = Orquestador(config)
    for nombre, agente in orq.agentes.items():
        estado = "activo" if config.activo(nombre) else "desactivado"
        tipo = "implementado" if agente.implementado else "esqueleto"
        print(f"- {agente.titulo}: {estado}, {tipo}. {agente.objetivo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
