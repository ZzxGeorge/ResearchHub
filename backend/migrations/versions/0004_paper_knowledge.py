"""Retire standalone vocabulary; categorize highlights and scope paper knowledge.

User-authorized vocabulary removal is soft deletion. Startup backs up before upgrade.
"""
import json
from datetime import datetime, timezone
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'

def upgrade():
    op.execute('ALTER TABLE nodes ADD COLUMN scope_paper_id TEXT REFERENCES nodes(id)')
    op.create_index('ix_nodes_scope_paper_id', 'nodes', ['scope_paper_id'])
    op.add_column('annotations', sa.Column('category', sa.Text(), nullable=False, server_default='important'))
    op.add_column('annotations', sa.Column('provenance', sa.Text(), nullable=False, server_default='personal'))
    conn = op.get_bind()
    at = datetime.now(timezone.utc).isoformat()
    conn.execute(sa.text("UPDATE annotations SET category=CASE label WHEN '重要内容' THEN 'important' WHEN '算法与方法' THEN 'algorithm' WHEN '数学与理论' THEN 'mathematics' WHEN '关键结论' THEN 'conclusion' WHEN '疑问' THEN 'question' ELSE 'custom' END"))
    conn.execute(sa.text("UPDATE nodes SET deleted=1, version=version+1, updated_at=:at WHERE kind='vocabulary' AND deleted=0"), {'at':at})
    conn.execute(sa.text("DELETE FROM search_index WHERE node_id IN (SELECT id FROM nodes WHERE kind='vocabulary')"))
    # Hide empty location markers created only for removed legacy words.
    conn.execute(sa.text("""UPDATE source_anchors SET deleted=1, version=version+1, updated_at=:at
        WHERE id IN (SELECT anchor_id FROM source_links JOIN nodes ON node_id=nodes.id WHERE nodes.kind='vocabulary')
        AND NOT EXISTS (SELECT 1 FROM annotations WHERE anchor_id=source_anchors.id AND deleted=0)
        AND NOT EXISTS (SELECT 1 FROM source_links JOIN nodes ON node_id=nodes.id
                        WHERE anchor_id=source_anchors.id AND nodes.kind!='vocabulary' AND nodes.deleted=0)"""), {'at':at})
    for paper_id, raw in conn.execute(sa.text('SELECT paper_id,data_json FROM paper_reading_states')).all():
        data = json.loads(raw)
        if data.get('panel_tab') in ['notes','vocabulary']:
            data['panel_tab'] = 'annotations'
        # The frontend upgrades legacy draft fields from either DB or native cache, retaining all text.
        conn.execute(sa.text('UPDATE paper_reading_states SET data_json=:data WHERE paper_id=:id'), {'data':json.dumps(data,ensure_ascii=False),'id':paper_id})

def downgrade():
    raise RuntimeError('Restore the automatic pre-upgrade backup into a new workspace; do not discard research history.')
