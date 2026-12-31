from datetime import timedelta
from unittest import TestCase
import datetime as dt
from sqlalchemy.orm import Session
from database import get_pgfin_engine
from functions import read_refundable_expenses


class TestIO(TestCase):
    def setUp(self):
        self.eng = get_pgfin_engine()
        self.session = Session(self.eng)

    def test_refundable_expenses(self):
        df = read_refundable_expenses(self.session, False)
        print(df)


    def tearDown(self):
        self.session.close()
        self.eng.dispose()
