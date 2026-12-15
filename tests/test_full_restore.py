import pytest
from app.services.full_restore_smoke import run_full_restore

@pytest.mark.parametrize("password",["","Ab12xy"])
def test_restore_every_operational_table_into_new_database(tmp_path,password):
    run_full_restore(tmp_path,password)
