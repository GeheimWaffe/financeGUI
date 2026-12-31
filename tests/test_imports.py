from datetime import datetime, date
from unittest import TestCase
from sqlalchemy.orm import Session
from streamlit.type_util import is_type

from database import get_pgfin_engine
from functions import read_index_from_database, get_last_updates_by_account


class TestImportUnitary(TestCase):
    def setUp(self) -> None:
        self.engine = get_pgfin_engine()

    def test_get_last_index(self):
        with Session(self.engine) as session:
            last_index = read_index_from_database(session)

        self.assertGreater(last_index, 0)
        print(f"last index found : {last_index}")

    def test_last_last_update(self):
        with Session(self.engine) as session:
            last_date = get_last_updates_by_account(session, 'Boursorama')

        self.assertTrue(isinstance(last_date, date) == True)



