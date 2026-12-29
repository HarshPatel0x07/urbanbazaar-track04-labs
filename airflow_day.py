"""Render two Airflow template expressions for a 02:00 and a 06:00 run, with the libraries Airflow uses.

This does not run Airflow. In Airflow 3 a cron schedule's logical date is the trigger time, and templates get it in
UTC, so this builds that value and renders the expressions a DAG author would write.
"""
import pendulum
from jinja2 import Environment

env = Environment()
ds = env.from_string("{{ logical_date.strftime('%Y-%m-%d') }}")  # what {{ ds }} gives
india = env.from_string("{{ logical_date.in_timezone('Asia/Kolkata').subtract(days=1).to_date_string() }}")

for clock in ("02:00", "06:00"):
    logical_date = pendulum.parse(f"2028-10-30 {clock}", tz="Asia/Kolkata").in_timezone("UTC")
    print(f"run at {clock} IST:  ds = {ds.render(logical_date=logical_date)},  "
          f"business date = {india.render(logical_date=logical_date)}")
