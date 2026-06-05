"""Add multi-tenant support: tenant table + tenant_id columns + cotizacion

Revision ID: e1a2b3c4d5e6
Revises: 0a86158419f6
Create Date: 2026-06-05 00:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "e1a2b3c4d5e6"
down_revision: Union[str, None] = "0a86158419f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── 1. Tabla tenant ──────────────────────────────────────────────
    op.create_table(
        "tenant",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("activo", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tenant_id"), "tenant", ["id"], unique=False)
    op.create_index(op.f("ix_tenant_slug"), "tenant", ["slug"], unique=True)

    # ── 2. tenant_id en taller ───────────────────────────────────────
    op.add_column("taller", sa.Column("tenant_id", sa.Integer(), nullable=True))
    op.create_index(op.f("ix_taller_tenant_id"), "taller", ["tenant_id"], unique=False)
    op.create_foreign_key("fk_taller_tenant", "taller", "tenant", ["tenant_id"], ["id"])

    # ── 3. tenant_id + rol en usuario ────────────────────────────────
    op.add_column("usuario", sa.Column("tenant_id", sa.Integer(), nullable=True))
    op.add_column(
        "usuario",
        sa.Column("rol", sa.String(length=30), server_default="admin_tenant", nullable=False),
    )
    op.create_index(op.f("ix_usuario_tenant_id"), "usuario", ["tenant_id"], unique=False)
    op.create_foreign_key("fk_usuario_tenant", "usuario", "tenant", ["tenant_id"], ["id"])

    # Ahora idTaller puede ser nullable (admin_plataforma no tiene taller)
    op.alter_column("usuario", "idTaller", existing_type=sa.String(length=10), nullable=True)

    # ── 4. tenant_id en cliente ──────────────────────────────────────
    op.add_column("cliente", sa.Column("tenant_id", sa.Integer(), nullable=True))
    op.create_index(op.f("ix_cliente_tenant_id"), "cliente", ["tenant_id"], unique=False)
    op.create_foreign_key("fk_cliente_tenant", "cliente", "tenant", ["tenant_id"], ["id"])

    # ── 5. tenant_id + campos nuevos en emergencia ───────────────────
    op.add_column("emergencia", sa.Column("tenant_id", sa.Integer(), nullable=True))
    op.add_column("emergencia", sa.Column("local_uuid", sa.String(length=36), nullable=True))
    op.add_column("emergencia", sa.Column("tiempo_estimado_min", sa.Integer(), nullable=True))
    op.create_index(op.f("ix_emergencia_tenant_id"), "emergencia", ["tenant_id"], unique=False)
    op.create_index(op.f("ix_emergencia_local_uuid"), "emergencia", ["local_uuid"], unique=True)
    op.create_foreign_key("fk_emergencia_tenant", "emergencia", "tenant", ["tenant_id"], ["id"])

    # ── 6. tenant_id + campos nuevos en pago ─────────────────────────
    op.add_column("pago", sa.Column("tenant_id", sa.Integer(), nullable=True))
    op.add_column("pago", sa.Column("mock_transaction_id", sa.String(length=100), nullable=True))
    op.add_column(
        "pago",
        sa.Column("gateway_usado", sa.String(length=20), server_default="mock", nullable=True),
    )
    op.create_index(op.f("ix_pago_tenant_id"), "pago", ["tenant_id"], unique=False)
    op.create_foreign_key("fk_pago_tenant", "pago", "tenant", ["tenant_id"], ["id"])

    # ── 7. tenant_id en mensajes_chat ────────────────────────────────
    op.add_column("mensajes_chat", sa.Column("tenant_id", sa.Integer(), nullable=True))
    op.create_index(
        op.f("ix_mensajes_chat_tenant_id"), "mensajes_chat", ["tenant_id"], unique=False
    )
    op.create_foreign_key(
        "fk_mensajes_chat_tenant", "mensajes_chat", "tenant", ["tenant_id"], ["id"]
    )

    # ── 8. Tabla cotizacion ──────────────────────────────────────────
    op.create_table(
        "cotizacion",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("emergencia_id", sa.Integer(), nullable=False),
        sa.Column("items", sa.JSON(), nullable=False),
        sa.Column("monto_total", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("tiempo_estimado_min", sa.Integer(), nullable=True),
        sa.Column("notas", sa.String(length=500), nullable=True),
        sa.Column(
            "estado", sa.String(length=20), server_default="pendiente", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tenant_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["emergencia_id"], ["emergencia.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cotizacion_id"), "cotizacion", ["id"], unique=False)
    op.create_index(
        op.f("ix_cotizacion_emergencia_id"), "cotizacion", ["emergencia_id"], unique=False
    )


def downgrade() -> None:
    op.drop_table("cotizacion")

    op.drop_constraint("fk_mensajes_chat_tenant", "mensajes_chat", type_="foreignkey")
    op.drop_index(op.f("ix_mensajes_chat_tenant_id"), table_name="mensajes_chat")
    op.drop_column("mensajes_chat", "tenant_id")

    op.drop_constraint("fk_pago_tenant", "pago", type_="foreignkey")
    op.drop_index(op.f("ix_pago_tenant_id"), table_name="pago")
    op.drop_column("pago", "gateway_usado")
    op.drop_column("pago", "mock_transaction_id")
    op.drop_column("pago", "tenant_id")

    op.drop_constraint("fk_emergencia_tenant", "emergencia", type_="foreignkey")
    op.drop_index(op.f("ix_emergencia_local_uuid"), table_name="emergencia")
    op.drop_index(op.f("ix_emergencia_tenant_id"), table_name="emergencia")
    op.drop_column("emergencia", "tiempo_estimado_min")
    op.drop_column("emergencia", "local_uuid")
    op.drop_column("emergencia", "tenant_id")

    op.drop_constraint("fk_cliente_tenant", "cliente", type_="foreignkey")
    op.drop_index(op.f("ix_cliente_tenant_id"), table_name="cliente")
    op.drop_column("cliente", "tenant_id")

    op.drop_constraint("fk_usuario_tenant", "usuario", type_="foreignkey")
    op.drop_index(op.f("ix_usuario_tenant_id"), table_name="usuario")
    op.drop_column("usuario", "rol")
    op.drop_column("usuario", "tenant_id")
    op.alter_column("usuario", "idTaller", existing_type=sa.String(length=10), nullable=False)

    op.drop_constraint("fk_taller_tenant", "taller", type_="foreignkey")
    op.drop_index(op.f("ix_taller_tenant_id"), table_name="taller")
    op.drop_column("taller", "tenant_id")

    op.drop_index(op.f("ix_tenant_slug"), table_name="tenant")
    op.drop_index(op.f("ix_tenant_id"), table_name="tenant")
    op.drop_table("tenant")
