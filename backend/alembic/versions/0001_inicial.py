"""cria usuarios, viagens e tokens revogados

Revision ID: 0001
Revises: 
Create Date: 2026-12-16 20:48:09.166555
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('tokens_revogados',
    sa.Column('jti', sa.String(length=64), nullable=False),
    sa.Column('expira_em', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revogado_em', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('jti', name=op.f('pk_tokens_revogados'))
    )
    with op.batch_alter_table('tokens_revogados', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_tokens_revogados_expira_em'), ['expira_em'], unique=False)

    op.create_table('usuarios',
    sa.Column('id', sa.String(length=128), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=True),
    sa.Column('nome', sa.String(length=200), nullable=True),
    sa.Column('eh_visitante', sa.Boolean(), nullable=False),
    sa.Column('criado_em', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_usuarios')),
    sa.UniqueConstraint('email', name=op.f('uq_usuarios_email'))
    )
    op.create_table('viagens',
    sa.Column('pk', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('roteiro_id', sa.String(length=128), nullable=False),
    sa.Column('usuario_id', sa.String(length=128), nullable=False),
    sa.Column('origem', sa.String(length=200), nullable=True),
    sa.Column('destino', sa.String(length=200), nullable=True),
    sa.Column('dados', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('criado_em', sa.DateTime(timezone=True), nullable=False),
    sa.Column('atualizado_em', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], name=op.f('fk_viagens_usuario_id_usuarios'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('pk', name=op.f('pk_viagens')),
    sa.UniqueConstraint('usuario_id', 'roteiro_id', name='uq_viagens_usuario_roteiro')
    )
    with op.batch_alter_table('viagens', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_viagens_usuario_id'), ['usuario_id'], unique=False)



def downgrade() -> None:
    with op.batch_alter_table('viagens', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_viagens_usuario_id'))

    op.drop_table('viagens')
    op.drop_table('usuarios')
    with op.batch_alter_table('tokens_revogados', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_tokens_revogados_expira_em'))

    op.drop_table('tokens_revogados')
