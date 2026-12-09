"""app_script 增加分类字段

Revision ID: 8a1c2d3e4f50
Revises: 7f3a9c1e2b45
Create Date: 2026-12-09 17:30:00.000000

用例管理新增「分类」（自由文本），列表支持按分类过滤。
"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

# revision identifiers, used by Alembic.
revision: str = '8a1c2d3e4f50'
down_revision: Union[str, Sequence[str], None] = '7f3a9c1e2b45'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    bind = op.get_bind()
    db_name = bind.execute(text('SELECT DATABASE()')).scalar()
    count = bind.execute(
        text(
            'SELECT COUNT(*) FROM information_schema.COLUMNS '
            'WHERE table_schema = :db AND table_name = :tbl AND column_name = :col'
        ),
        {'db': db_name, 'tbl': table, 'col': column},
    ).scalar()
    return bool(count)


def upgrade() -> None:
    if _has_column('app_script', 'category'):
        return  # create_all 新建的库已包含该列
    op.execute(
        "ALTER TABLE app_script ADD COLUMN category VARCHAR(64) NULL "
        "COMMENT '用例分类（自由文本，可选）' AFTER target_app"
    )
    op.create_index('ix_app_script_category', 'app_script', ['category'])


def downgrade() -> None:
    if not _has_column('app_script', 'category'):
        return
    op.drop_index('ix_app_script_category', table_name='app_script')
    op.execute('ALTER TABLE app_script DROP COLUMN category')