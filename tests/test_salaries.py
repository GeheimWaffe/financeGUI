from datetime import datetime, date
from unittest import TestCase
from sqlalchemy.orm import Session
from streamlit.type_util import is_type

from database import get_pgfin_engine
from functions import read_index_from_database, get_last_updates_by_account, read_salaries


class TestSalariesUnitary(TestCase):
    def setUp(self) -> None:
        self.engine = get_pgfin_engine()

    def test_get_salaries(self):
        mois = date.today().replace(day=1)
        with Session(self.engine) as session:
            salaire = read_salaries(session, mois)

        self.assertIsNotNone(salaire, f"Couldn't find salary for month {mois}")


