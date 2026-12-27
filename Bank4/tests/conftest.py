"""A clean test database. Never rewind an accepted offer in the operational database."""
import pytest, psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from bank.common import connect,config
from bank.initialise import initialise

@pytest.fixture(scope='session')
def baseline():
 with connect() as current:
  current.autocommit=True
  if not current.execute("select 1 from pg_database where datname='bank4_tests'").fetchone():
   current.execute('create database bank4_tests')
  with psycopg.connect(host='127.0.0.1',port=55434,dbname='bank4_tests',user='bank',password=config()['PG_SECRET'],row_factory=dict_row,options='-c timezone=UTC') as dst:
   initialise(dst)
   for table in ('feature_snapshots','risk_scores'):
    for row in current.execute(f'select * from {table}').fetchall():
     dst.execute(f"insert into {table} values("+','.join(['%s']*len(row))+") on conflict do nothing",
       [Jsonb(v) if isinstance(v,dict) else v for v in row.values()])
   dst.commit()
   yield dst
   dst.rollback()
