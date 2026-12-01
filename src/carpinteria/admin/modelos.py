"""Tablas de la base de datos Database_Carpentry (SQLAlchemy 2).

Las fechas con hora se guardan en UTC sin zona (DATETIME de MariaDB) y se leen
como `datetime` con zona UTC, así se pueden comparar con datetime.now(timezone.utc).
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (BigInteger, Boolean, Date, DateTime, Enum, Float, ForeignKey, Index, Integer,
                        LargeBinary, Numeric, String, Text, TypeDecorator, func)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def ahora() -> datetime:
    return datetime.now(timezone.utc)


class FechaHoraUTC(TypeDecorator):
    """DATETIME en UTC: convierte al guardar y añade la zona al leer."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, valor, dialecto):
        if valor is None:
            return None
        if valor.tzinfo is None:
            raise ValueError("Usa fechas con zona horaria: datetime.now(timezone.utc)")
        return valor.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, valor, dialecto):
        return valor.replace(tzinfo=timezone.utc) if valor is not None else None


class Base(DeclarativeBase):
    pass


def _creado():
    return mapped_column(FechaHoraUTC, nullable=False, default=ahora, server_default=func.now())


# --- Acceso al panel ---

ROLES = ("admin", "editor")


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(190), unique=True, nullable=False)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    rol: Mapped[str] = mapped_column(Enum(*ROLES, name="rol"), nullable=False, default="editor",
                                     server_default="editor")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)  # argon2id
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
    ultimo_acceso: Mapped[datetime | None] = mapped_column(FechaHoraUTC)
    creado_en: Mapped[datetime] = _creado()


class Sesion(Base):
    __tablename__ = "sesiones"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)  # SHA-256 del token
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    ip: Mapped[str] = mapped_column(String(45), nullable=False)
    creada_en: Mapped[datetime] = _creado()
    expira_en: Mapped[datetime] = mapped_column(FechaHoraUTC, nullable=False, index=True)
    usuario: Mapped[Usuario] = relationship(lazy="joined")


class IntentoLogin(Base):
    __tablename__ = "intentos_login"
    __table_args__ = (Index("idx_intentos", "email", "ip", "creado_en"),)
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    email: Mapped[str] = mapped_column(String(190), nullable=False)
    ip: Mapped[str] = mapped_column(String(45), nullable=False)
    exito: Mapped[bool] = mapped_column(Boolean, nullable=False)
    creado_en: Mapped[datetime] = _creado()


# --- Clientes ---

class Cliente(Base):
    __tablename__ = "clientes"
    __table_args__ = (Index("ft_clientes", "nombre", "email", mysql_prefix="FULLTEXT"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    nif: Mapped[str | None] = mapped_column(String(20), unique=True)
    email: Mapped[str | None] = mapped_column(String(190))
    telefono: Mapped[str | None] = mapped_column(String(30))
    ciudad: Mapped[str | None] = mapped_column(String(100), index=True)
    notas: Mapped[str | None] = mapped_column(Text)
    drive_folder_id: Mapped[str | None] = mapped_column(String(100))  # subcarpeta en Drive/Clientes
    creado_en: Mapped[datetime] = _creado()
    actualizado_en: Mapped[datetime] = mapped_column(FechaHoraUTC, nullable=False, default=ahora,
                                                     onupdate=ahora, server_default=func.now())


class Contacto(Base):
    __tablename__ = "contactos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    cargo: Mapped[str | None] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(190))
    telefono: Mapped[str | None] = mapped_column(String(30))


class Direccion(Base):
    __tablename__ = "direcciones"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False)
    tipo: Mapped[str] = mapped_column(Enum("facturacion", "obra", name="tipo_direccion"), nullable=False)
    linea: Mapped[str] = mapped_column(String(200), nullable=False)
    cp: Mapped[str | None] = mapped_column(String(10))
    ciudad: Mapped[str] = mapped_column(String(100), nullable=False)
    provincia: Mapped[str | None] = mapped_column(String(100))


# --- Catálogo ---

class Impuesto(Base):
    __tablename__ = "impuestos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(50), nullable=False)
    porcentaje: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)


class Producto(Base):
    __tablename__ = "productos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    tipo: Mapped[str] = mapped_column(Enum("material", "producto", "servicio", name="tipo_producto"),
                                      nullable=False)
    unidad: Mapped[str] = mapped_column(String(20), nullable=False, default="ud", server_default="ud")
    precio: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    impuesto_id: Mapped[int | None] = mapped_column(ForeignKey("impuestos.id"))
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")


# --- Ventas ---

class Presupuesto(Base):
    __tablename__ = "presupuestos"
    __table_args__ = (Index("idx_presupuestos_estado_fecha", "estado", "fecha"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    numero: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)  # P-2026-0001
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    valido_hasta: Mapped[date | None] = mapped_column(Date)
    estado: Mapped[str] = mapped_column(
        Enum("borrador", "enviado", "aceptado", "rechazado", name="estado_presupuesto"),
        nullable=False, default="borrador", server_default="borrador")
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0, server_default="0")
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    # Lo que escribió el cliente en el formulario público (vacío si se creó desde el panel).
    solicitud: Mapped[str | None] = mapped_column(Text)


class PresupuestoDetalle(Base):
    __tablename__ = "presupuesto_detalles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    presupuesto_id: Mapped[int] = mapped_column(ForeignKey("presupuestos.id", ondelete="CASCADE"),
                                                nullable=False)
    producto_id: Mapped[int | None] = mapped_column(ForeignKey("productos.id"))
    descripcion: Mapped[str] = mapped_column(String(255), nullable=False)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    impuesto_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)


class Factura(Base):  # sin líneas en fase 1
    __tablename__ = "facturas"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    numero: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)  # F-2026-0001
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    presupuesto_id: Mapped[int | None] = mapped_column(ForeignKey("presupuestos.id"))
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    base_imponible: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    impuesto_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    estado: Mapped[str] = mapped_column(Enum("emitida", "pagada", "anulada", name="estado_factura"),
                                        nullable=False, default="emitida", server_default="emitida")


class Contrato(Base):
    __tablename__ = "contratos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    presupuesto_id: Mapped[int | None] = mapped_column(ForeignKey("presupuestos.id"))
    titulo: Mapped[str] = mapped_column(String(150), nullable=False)
    fecha_firma: Mapped[date | None] = mapped_column(Date)
    estado: Mapped[str] = mapped_column(
        Enum("pendiente", "firmado", "finalizado", "cancelado", name="estado_contrato"),
        nullable=False, default="pendiente", server_default="pendiente")


# --- Compras ---

class Proveedor(Base):
    __tablename__ = "proveedores"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    nif: Mapped[str | None] = mapped_column(String(20), unique=True)
    email: Mapped[str | None] = mapped_column(String(190))
    telefono: Mapped[str | None] = mapped_column(String(30))


class Compra(Base):
    __tablename__ = "compras"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    proveedor_id: Mapped[int] = mapped_column(ForeignKey("proveedores.id"), nullable=False)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    numero_factura_proveedor: Mapped[str | None] = mapped_column(String(50))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=0, server_default="0")


class CompraDetalle(Base):
    __tablename__ = "compra_detalles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    compra_id: Mapped[int] = mapped_column(ForeignKey("compras.id", ondelete="CASCADE"), nullable=False)
    producto_id: Mapped[int | None] = mapped_column(ForeignKey("productos.id"))
    descripcion: Mapped[str] = mapped_column(String(255), nullable=False)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)


# --- Archivos de Google Drive vinculados a cualquier registro ---

ENTIDADES = ("cliente", "presupuesto", "factura", "contrato", "compra", "proveedor")
TIPOS_DOCUMENTO = ("presupuesto_pdf", "factura_pdf", "contrato", "foto", "otro")


class Documento(Base):
    __tablename__ = "documentos"
    __table_args__ = (Index("idx_documentos_entidad", "entidad", "entidad_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entidad: Mapped[str] = mapped_column(Enum(*ENTIDADES, name="entidad_documento"), nullable=False)
    entidad_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tipo: Mapped[str] = mapped_column(Enum(*TIPOS_DOCUMENTO, name="tipo_documento"), nullable=False)
    nombre: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    tamano_bytes: Mapped[int | None] = mapped_column(BigInteger)
    drive_file_id: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    drive_web_link: Mapped[str | None] = mapped_column(String(500))
    descripcion: Mapped[str | None] = mapped_column(String(255))
    subido_por: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"))
    subido_en: Mapped[datetime] = mapped_column(FechaHoraUTC, nullable=False, default=ahora,
                                                server_default=func.now())


# --- Base de conocimiento del asistente (RAG) ---
# Documentos de data/knowledge troceados en fragmentos, cada uno con su vector
# (embedding) para buscar por significado. No guardan datos de clientes.

class DocumentoConocimiento(Base):
    __tablename__ = "rag_documentos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ruta: Mapped[str] = mapped_column(String(190), unique=True, nullable=False)  # nombre en data/knowledge
    titulo: Mapped[str] = mapped_column(String(255), nullable=False)
    hash_contenido: Mapped[str] = mapped_column(String(64), nullable=False)  # SHA-256 del archivo
    modelo: Mapped[str] = mapped_column(String(150), nullable=False)  # modelo de embeddings usado
    num_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    tamano_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    indexado_en: Mapped[datetime] = mapped_column(FechaHoraUTC, nullable=False, default=ahora,
                                                  server_default=func.now())


class ChunkConocimiento(Base):
    __tablename__ = "rag_chunks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    documento_id: Mapped[int] = mapped_column(ForeignKey("rag_documentos.id", ondelete="CASCADE"),
                                              nullable=False, index=True)
    orden: Mapped[int] = mapped_column(Integer, nullable=False)
    seccion: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default="")
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    hash_contenido: Mapped[str] = mapped_column(String(64), nullable=False)  # SHA-256 de lo que se vectoriza
    embedding: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)  # float32, norma 1


class ConsultaConocimiento(Base):
    """Cada búsqueda del asistente: sirve para medir cuántas se quedan sin respuesta."""
    __tablename__ = "rag_consultas"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    consulta: Mapped[str] = mapped_column(String(300), nullable=False)
    resultados: Mapped[int] = mapped_column(Integer, nullable=False)  # fragmentos que superaron el umbral
    mejor_puntuacion: Mapped[float | None] = mapped_column(Float)
    creado_en: Mapped[datetime] = mapped_column(FechaHoraUTC, nullable=False, default=ahora,
                                                server_default=func.now(), index=True)
