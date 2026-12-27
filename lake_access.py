from bootstrap import *
import sys, re

table = sys.argv[1]
assert re.fullmatch("b4_[0-9a-f]{12}", table)
keys = dict(
    x.split("=", 1) for x in Path(sys.argv[2]).read_text().splitlines() if "=" in x
)
sql(
    "CREATE USER IF NOT EXISTS 'retention'@'%' IDENTIFIED BY '"
    + keys["READER_SECRET"]
    + "'"
)
sql("GRANT SELECT_PRIV ON lake.bank." + table + " TO 'retention'@'%'")
