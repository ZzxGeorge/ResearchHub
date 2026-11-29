"""Paper folders and many-to-many membership with independent reading order."""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'

def upgrade():
    op.create_table('paper_folders',
        sa.Column('id',sa.String(),primary_key=True),
        sa.Column('name',sa.Text(),nullable=False),
        sa.Column('normalized_name',sa.Text(),nullable=False),
        sa.Column('description',sa.Text(),nullable=False),
        sa.Column('version',sa.Integer(),nullable=False),
        sa.Column('deleted',sa.Boolean(),nullable=False),
        sa.Column('created_at',sa.String(),nullable=False),
        sa.Column('updated_at',sa.String(),nullable=False))
    op.create_index('uq_paper_folders_active_name','paper_folders',['normalized_name'],unique=True,sqlite_where=sa.text('deleted = 0'))
    op.create_table('paper_folder_memberships',
        sa.Column('folder_id',sa.String(),sa.ForeignKey('paper_folders.id'),primary_key=True),
        sa.Column('paper_id',sa.String(),sa.ForeignKey('nodes.id'),primary_key=True),
        sa.Column('position',sa.Integer(),nullable=False),
        sa.Column('created_at',sa.String(),nullable=False))
    op.create_index('ix_paper_folder_memberships_paper_id','paper_folder_memberships',['paper_id'])
    op.create_table('paper_folder_states',
        sa.Column('paper_id',sa.String(),sa.ForeignKey('nodes.id'),primary_key=True),
        sa.Column('version',sa.Integer(),nullable=False))

def downgrade():
    raise RuntimeError('Restore a pre-upgrade backup into a separate workspace; folder history must not be discarded.')
