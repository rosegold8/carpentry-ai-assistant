"""Esquema inicial (fase 1): acceso al panel, clientes, catálogo, ventas, compras y documentos de Drive.

Revision ID: 0001
Revises: 
Create Date: 2026-11-10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Fechas con hora en UTC (la app convierte con FechaHoraUTC).
    op.create_table('clientes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nombre', sa.String(length=150), nullable=False),
    sa.Column('nif', sa.String(length=20), nullable=True),
    sa.Column('email', sa.String(length=190), nullable=True),
    sa.Column('telefono', sa.String(length=30), nullable=True),
    sa.Column('ciudad', sa.String(length=100), nullable=True),
    sa.Column('notas', sa.Text(), nullable=True),
    sa.Column('drive_folder_id', sa.String(length=100), nullable=True),
    sa.Column('creado_en', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('actualizado_en', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('nif')
    )
    op.create_index('ft_clientes', 'clientes', ['nombre', 'email'], unique=False, mysql_prefix='FULLTEXT')
    op.create_index(op.f('ix_clientes_ciudad'), 'clientes', ['ciudad'], unique=False)
    op.create_table('impuestos',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nombre', sa.String(length=50), nullable=False),
    sa.Column('porcentaje', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('intentos_login',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('email', sa.String(length=190), nullable=False),
    sa.Column('ip', sa.String(length=45), nullable=False),
    sa.Column('exito', sa.Boolean(), nullable=False),
    sa.Column('creado_en', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_intentos', 'intentos_login', ['email', 'ip', 'creado_en'], unique=False)
    op.create_table('proveedores',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nombre', sa.String(length=150), nullable=False),
    sa.Column('nif', sa.String(length=20), nullable=True),
    sa.Column('email', sa.String(length=190), nullable=True),
    sa.Column('telefono', sa.String(length=30), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('nif')
    )
    op.create_table('usuarios',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=190), nullable=False),
    sa.Column('nombre', sa.String(length=120), nullable=False),
    sa.Column('rol', sa.Enum('admin', 'editor', name='rol'), server_default='editor', nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('activo', sa.Boolean(), server_default='1', nullable=False),
    sa.Column('ultimo_acceso', sa.DateTime(), nullable=True),
    sa.Column('creado_en', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email')
    )
    op.create_table('compras',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('proveedor_id', sa.Integer(), nullable=False),
    sa.Column('fecha', sa.Date(), nullable=False),
    sa.Column('numero_factura_proveedor', sa.String(length=50), nullable=True),
    sa.Column('total', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False),
    sa.ForeignKeyConstraint(['proveedor_id'], ['proveedores.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('contactos',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('cliente_id', sa.Integer(), nullable=False),
    sa.Column('nombre', sa.String(length=150), nullable=False),
    sa.Column('cargo', sa.String(length=100), nullable=True),
    sa.Column('email', sa.String(length=190), nullable=True),
    sa.Column('telefono', sa.String(length=30), nullable=True),
    sa.ForeignKeyConstraint(['cliente_id'], ['clientes.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('direcciones',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('cliente_id', sa.Integer(), nullable=False),
    sa.Column('tipo', sa.Enum('facturacion', 'obra', name='tipo_direccion'), nullable=False),
    sa.Column('linea', sa.String(length=200), nullable=False),
    sa.Column('cp', sa.String(length=10), nullable=True),
    sa.Column('ciudad', sa.String(length=100), nullable=False),
    sa.Column('provincia', sa.String(length=100), nullable=True),
    sa.ForeignKeyConstraint(['cliente_id'], ['clientes.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('documentos',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entidad', sa.Enum('cliente', 'presupuesto', 'factura', 'contrato', 'compra', 'proveedor', name='entidad_documento'), nullable=False),
    sa.Column('entidad_id', sa.Integer(), nullable=False),
    sa.Column('tipo', sa.Enum('presupuesto_pdf', 'factura_pdf', 'contrato', 'foto', 'otro', name='tipo_documento'), nullable=False),
    sa.Column('nombre', sa.String(length=255), nullable=False),
    sa.Column('mime_type', sa.String(length=100), nullable=False),
    sa.Column('tamano_bytes', sa.BigInteger(), nullable=True),
    sa.Column('drive_file_id', sa.String(length=100), nullable=False),
    sa.Column('drive_web_link', sa.String(length=500), nullable=True),
    sa.Column('descripcion', sa.String(length=255), nullable=True),
    sa.Column('subido_por', sa.Integer(), nullable=True),
    sa.Column('subido_en', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['subido_por'], ['usuarios.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('drive_file_id')
    )
    op.create_index('idx_documentos_entidad', 'documentos', ['entidad', 'entidad_id'], unique=False)
    op.create_table('presupuestos',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('numero', sa.String(length=20), nullable=False),
    sa.Column('cliente_id', sa.Integer(), nullable=False),
    sa.Column('fecha', sa.Date(), nullable=False),
    sa.Column('valido_hasta', sa.Date(), nullable=True),
    sa.Column('estado', sa.Enum('borrador', 'enviado', 'aceptado', 'rechazado', name='estado_presupuesto'), server_default='borrador', nullable=False),
    sa.Column('total', sa.Numeric(precision=12, scale=2), server_default='0', nullable=False),
    sa.Column('creado_por', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['cliente_id'], ['clientes.id'], ),
    sa.ForeignKeyConstraint(['creado_por'], ['usuarios.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('numero')
    )
    op.create_index('idx_presupuestos_estado_fecha', 'presupuestos', ['estado', 'fecha'], unique=False)
    op.create_table('productos',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nombre', sa.String(length=150), nullable=False),
    sa.Column('tipo', sa.Enum('material', 'producto', 'servicio', name='tipo_producto'), nullable=False),
    sa.Column('unidad', sa.String(length=20), server_default='ud', nullable=False),
    sa.Column('precio', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('impuesto_id', sa.Integer(), nullable=True),
    sa.Column('activo', sa.Boolean(), server_default='1', nullable=False),
    sa.ForeignKeyConstraint(['impuesto_id'], ['impuestos.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('sesiones',
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('csrf_token', sa.String(length=64), nullable=False),
    sa.Column('ip', sa.String(length=45), nullable=False),
    sa.Column('creada_en', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('expira_en', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('token_hash')
    )
    op.create_index(op.f('ix_sesiones_expira_en'), 'sesiones', ['expira_en'], unique=False)
    op.create_table('compra_detalles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('compra_id', sa.Integer(), nullable=False),
    sa.Column('producto_id', sa.Integer(), nullable=True),
    sa.Column('descripcion', sa.String(length=255), nullable=False),
    sa.Column('cantidad', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('precio_unitario', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.ForeignKeyConstraint(['compra_id'], ['compras.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['producto_id'], ['productos.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('contratos',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('cliente_id', sa.Integer(), nullable=False),
    sa.Column('presupuesto_id', sa.Integer(), nullable=True),
    sa.Column('titulo', sa.String(length=150), nullable=False),
    sa.Column('fecha_firma', sa.Date(), nullable=True),
    sa.Column('estado', sa.Enum('pendiente', 'firmado', 'finalizado', 'cancelado', name='estado_contrato'), server_default='pendiente', nullable=False),
    sa.ForeignKeyConstraint(['cliente_id'], ['clientes.id'], ),
    sa.ForeignKeyConstraint(['presupuesto_id'], ['presupuestos.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('facturas',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('numero', sa.String(length=20), nullable=False),
    sa.Column('cliente_id', sa.Integer(), nullable=False),
    sa.Column('presupuesto_id', sa.Integer(), nullable=True),
    sa.Column('fecha', sa.Date(), nullable=False),
    sa.Column('base_imponible', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('impuesto_pct', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('total', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('estado', sa.Enum('emitida', 'pagada', 'anulada', name='estado_factura'), server_default='emitida', nullable=False),
    sa.ForeignKeyConstraint(['cliente_id'], ['clientes.id'], ),
    sa.ForeignKeyConstraint(['presupuesto_id'], ['presupuestos.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('numero')
    )
    op.create_index(op.f('ix_facturas_fecha'), 'facturas', ['fecha'], unique=False)
    op.create_table('presupuesto_detalles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('presupuesto_id', sa.Integer(), nullable=False),
    sa.Column('producto_id', sa.Integer(), nullable=True),
    sa.Column('descripcion', sa.String(length=255), nullable=False),
    sa.Column('cantidad', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('precio_unitario', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('impuesto_pct', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.ForeignKeyConstraint(['presupuesto_id'], ['presupuestos.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['producto_id'], ['productos.id'], ),
    sa.PrimaryKeyConstraint('id')
    )


def downgrade() -> None:
    # Fechas con hora en UTC (la app convierte con FechaHoraUTC).
    op.drop_table('presupuesto_detalles')
    op.drop_index(op.f('ix_facturas_fecha'), table_name='facturas')
    op.drop_table('facturas')
    op.drop_table('contratos')
    op.drop_table('compra_detalles')
    op.drop_index(op.f('ix_sesiones_expira_en'), table_name='sesiones')
    op.drop_table('sesiones')
    op.drop_table('productos')
    op.drop_index('idx_presupuestos_estado_fecha', table_name='presupuestos')
    op.drop_table('presupuestos')
    op.drop_index('idx_documentos_entidad', table_name='documentos')
    op.drop_table('documentos')
    op.drop_table('direcciones')
    op.drop_table('contactos')
    op.drop_table('compras')
    op.drop_table('usuarios')
    op.drop_table('proveedores')
    op.drop_index('idx_intentos', table_name='intentos_login')
    op.drop_table('intentos_login')
    op.drop_table('impuestos')
    op.drop_index(op.f('ix_clientes_ciudad'), table_name='clientes')
    op.drop_index('ft_clientes', table_name='clientes', mysql_prefix='FULLTEXT')
    op.drop_table('clientes')
