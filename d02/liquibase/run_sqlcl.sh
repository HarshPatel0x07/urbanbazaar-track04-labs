#!/usr/bin/env bash
# D02: Liquibase (inside SQLcl) against Oracle. Each step prints its commands, output and exit code.
set -uo pipefail
cd "$(dirname "$0")"
HOST=//127.0.0.1:1521/FREEPDB1

step() {  # step NAME USER DIR COMMAND...
  local name=$1 user=$2 dir=$3
  shift 3
  {
    echo "WHENEVER SQLERROR EXIT SQL.SQLCODE"
    echo "SET SQLFORMAT ANSICONSOLE"
    echo "SET PAGESIZE 100"
    echo "SET LINESIZE 120"
    printf '%s\n' "$@"
    echo "EXIT"
  } > /tmp/d02_step.sql
  echo "### BEGIN $name"
  printf 'SQL> %s\n' "$@"
  (cd "$dir" && timeout 240 "$SQLCL" -S -L "$user/$APP_PASSWORD@$HOST" @/tmp/d02_step.sql < /dev/null) 2>&1
  local rc=$?
  echo "### END $name exit=$rc"
}

controller() {  # controller NAME FILE...
  local name=$1
  shift
  {
    echo '<?xml version="1.0" encoding="UTF-8"?>'
    echo '<databaseChangeLog xmlns="http://www.liquibase.org/xml/ns/dbchangelog"'
    echo '  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
    echo '  xsi:schemaLocation="http://www.liquibase.org/xml/ns/dbchangelog http://www.liquibase.org/xml/ns/dbchangelog/dbchangelog-latest.xsd">'
    for f in "$@"; do echo "  <include file=\"$f\" relativeToChangelogFile=\"true\"/>"; done
    echo '</databaseChangeLog>'
  } > "$name"
}

R1=(changes/001_create_sales.sql changes/002_seed_lines.sql changes/003_revenue_view.sql
  changes/004_dev_sample.sql changes/005_amount_check.sql changes/006_amount_index.sql
  changes/007_table_comment.sql)
controller stage1.xml "${R1[@]}"
controller stage2.xml "${R1[@]}" changes/008_rename_net_sales.sql
controller stage3.xml "${R1[@]}" changes/008_rename_net_sales.sql changes/009_restore_net_sales.sql
S4=("${R1[@]}" changes/008_rename_net_sales.sql changes/009_restore_net_sales.sql
  changes/010_expand_net_revenue.sql changes/011_backfill_net_revenue.sql)
controller stage4.xml "${S4[@]}"
controller stage5.xml "${S4[@]}" changes/012_require_net_revenue.sql
controller stage6.xml "${S4[@]}" changes/012_require_net_revenue.sql changes/013_add_sales_channel.sql

step version d02_prod . "lb version"
step first_update d02_prod . "lb update -changelog-file stage1.xml -contexts prod"
step history d02_prod . "lb history"
step replay d02_prod . "lb update -changelog-file stage1.xml -contexts prod"
step ledger d02_prod . \
  "SELECT orderexecuted AS n, id, author, filename, exectype, md5sum FROM databasechangelog ORDER BY 1;" \
  "SELECT order_id, line_no, net_sales FROM t04_sales ORDER BY 1, 2;"
step no_contexts d02_ctx . "lb update -changelog-file stage1.xml" \
  "SELECT order_id, line_no, net_sales FROM t04_sales ORDER BY 1, 2;"
step preview d02_prod . "lb update-sql -changelog-file stage2.xml -contexts prod"
step rename d02_prod . "lb update -changelog-file stage2.xml -contexts prod"
step report_broken d02_prod . "SELECT order_id, SUM(net_sales) AS revenue FROM t04_sales GROUP BY order_id;"
step view_broken d02_prod . \
  "SELECT object_name, status FROM user_objects WHERE object_type = 'VIEW';" \
  "SELECT order_id, revenue FROM neha_revenue;"
step roll_forward d02_prod . "lb update -changelog-file stage3.xml -contexts prod" \
  "SELECT order_id, revenue FROM neha_revenue;" \
  "SELECT object_name, status FROM user_objects WHERE object_type = 'VIEW';"

cp changes/002_seed_lines.sql /tmp/002.bak
echo '$ sed -i "s/88.00);/89.00);/" changes/002_seed_lines.sql'
sed -i 's/88\.00);/89.00);/' changes/002_seed_lines.sql
step checksum d02_prod . "lb update -changelog-file stage3.xml -contexts prod"
cp /tmp/002.bak changes/002_seed_lines.sql
echo '$ add spaces inside the VALUES lists of changes/002_seed_lines.sql'
sed -i 's/VALUES (250000, \([12]\), /VALUES   (250000,   \1,   /' changes/002_seed_lines.sql
grep -c 'VALUES   (' changes/002_seed_lines.sql
step whitespace d02_prod . "lb update -changelog-file stage3.xml -contexts prod"
cp /tmp/002.bak changes/002_seed_lines.sql

step path_first d02_path . "lb update -changelog-file path_demo/plain.sql"
step path_again d02_path path_demo "lb update -changelog-file plain.sql"
step pinned_first d02_path . "lb update -changelog-file path_demo/pinned.sql"
step pinned_again d02_path path_demo "lb update -changelog-file pinned.sql" \
  "SELECT id, author, filename FROM databasechangelog ORDER BY orderexecuted;"

step empty_ci d02_empty . "lb update -changelog-file changes/001_create_sales.sql" \
  "lb update -changelog-file bad/one_step.sql"
step populated_prep d02_pop . "lb update -changelog-file changes/001_create_sales.sql" \
  "lb update -changelog-file changes/002_seed_lines.sql"
step preview_ok d02_pop . "lb update-sql -changelog-file bad/one_step.sql"
step half d02_pop . "lb update -changelog-file bad/one_step.sql"
step half_state d02_pop . \
  "SELECT column_name, nullable FROM user_tab_columns WHERE table_name = 'T04_SALES' ORDER BY column_id;" \
  "SELECT orderexecuted AS n, id, author, exectype FROM databasechangelog ORDER BY 1;" \
  "SELECT column_name FROM user_tab_columns WHERE table_name = 'DATABASECHANGELOG_ACTIONS' ORDER BY column_id;"
step half_rerun d02_pop . "lb update -changelog-file bad/one_step.sql"
step count_trap d02_pop . \
  "SELECT COUNT(net_revenue) AS count_column, COUNT(*) AS count_rows FROM t04_sales WHERE net_revenue IS NULL;"

step expand d02_prod . "lb update -changelog-file stage4.xml -contexts prod" \
  "SELECT order_id, line_no, net_sales, net_revenue FROM t04_sales ORDER BY 1, 2;"
step late_writer d02_prod . "ALTER TRIGGER t04_sales_bridge DISABLE;" \
  "INSERT INTO t04_sales (order_id, line_no, net_sales) VALUES (250000, 3, 1070.40);" \
  "COMMIT;" "ALTER TRIGGER t04_sales_bridge ENABLE;"
step precondition d02_prod . "lb update -changelog-file stage5.xml -contexts prod"
step fix_gap d02_prod . "UPDATE t04_sales SET net_revenue = net_sales WHERE net_revenue IS NULL;" \
  "COMMIT;" "lb update -changelog-file stage5.xml -contexts prod"
step both_writers d02_prod . \
  "INSERT INTO t04_sales (order_id, line_no, net_sales) VALUES (250001, 1, 10.00);" \
  "INSERT INTO t04_sales (order_id, line_no, net_revenue) VALUES (250001, 2, 20.00);" \
  "UPDATE t04_sales SET net_revenue = 132.00 WHERE order_id = 250000 AND line_no = 2;" \
  "SELECT order_id, line_no, net_sales, net_revenue FROM t04_sales ORDER BY 1, 2;" \
  "ROLLBACK;"
step rollback_preview d02_prod . "lb rollback-count-sql -count 3 -changelog-file stage5.xml -contexts prod"
step rollback_one d02_prod . "lb rollback-count -count 1 -changelog-file stage5.xml -contexts prod" \
  "SELECT column_name, nullable FROM user_tab_columns WHERE table_name = 'T04_SALES' ORDER BY column_id;"
step rohan d02_prod . "lb update -changelog-file stage6.xml -contexts prod" "lb history"
step stale_lock d02_prod . \
  "UPDATE databasechangeloglock SET locked = 1, lockgranted = SYSTIMESTAMP, lockedby = 'crashed-runner';" \
  "COMMIT;" "lb list-locks" "lb release-locks" "lb list-locks"

step existing d02_base . "@changes/001_create_sales.sql" "@changes/002_seed_lines.sql" \
  "@changes/003_revenue_view.sql" "@changes/005_amount_check.sql" "@changes/006_amount_index.sql" \
  "@changes/007_table_comment.sql" "COMMIT;"
step baseline d02_base . "lb changelog-sync -changelog-file stage1.xml -contexts prod" "lb history" \
  "lb update -changelog-file stage1.xml -contexts prod"

mkdir -p /tmp/gen
step generate d02_base /tmp/gen "lb generate-schema"
echo "### BEGIN generated_files"
(cd /tmp/gen && find . -type f | sort)
echo "--- controller.xml"
sed -n '1,30p' /tmp/gen/controller.xml
echo "### END generated_files exit=0"
