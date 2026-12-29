#!/usr/bin/env bash
# D02: Flyway Community against Oracle: duplicate versions, checksums, repeatables and baseline.
set -uo pipefail
cd "$(dirname "$0")"
mkdir -p /tmp/fly && cp sql/* /tmp/fly/
chmod -R a+rX /tmp/fly

fly() {  # fly NAME USER ARGS...
  local name=$1 user=$2
  shift 2
  echo "### BEGIN $name"
  echo "\$ flyway $*"
  docker run --rm --network host -v /tmp/fly:/flyway/sql:ro flyway/flyway:13.15.0 \
    -url=jdbc:oracle:thin:@//127.0.0.1:1521/FREEPDB1 -user="$user" -password="$APP_PASSWORD" "$@" 2>&1 |
    grep -v -e 'by Redgate' -e 'Licensed' -e '^$' -e 'See release notes' -e 'https://'
  local rc=${PIPESTATUS[0]}
  echo "### END $name exit=$rc"
}

fly migrate d02_fly migrate
cp dup/V008__add_sales_channel.sql /tmp/fly/
echo '$ cp dup/V008__add_sales_channel.sql sql/'
fly duplicate d02_fly migrate
rm /tmp/fly/V008__add_sales_channel.sql
cp dup/V008__add_sales_channel.sql /tmp/fly/V009__add_sales_channel.sql
echo '$ mv sql/V008__add_sales_channel.sql sql/V009__add_sales_channel.sql'
fly renumbered d02_fly migrate
sed -i 's/88\.00)/89.00)/' /tmp/fly/V002__seed_lines.sql
echo '$ sed -i "s/88.00)/89.00)/" sql/V002__seed_lines.sql'
fly validate d02_fly validate
cp sql/V002__seed_lines.sql /tmp/fly/
sed -i 's/AS revenue/AS net_revenue_total/' /tmp/fly/R__revenue_view.sql
echo '$ change a column name inside sql/R__revenue_view.sql'
fly repeatable d02_fly migrate
fly info d02_fly info
fly baseline d02_flybase -baselineVersion=8 baseline
fly after_baseline d02_flybase info
